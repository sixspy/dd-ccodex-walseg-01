"""投喂作业：扫页、记账、隔离（walseg-01 乙路径口径）。

定调（见 :mod:`walseg.wal.magic_policy`）：

* 魔数四字节撕裂的定长页 → ``TORN_MAGIC``，精准剥离，整页 hex 持久化进
  隔离廊（``quarantine_rows``，带实际魔数字节与策略版本）；
* 同批魔数与布局完备的合规页 → 照常写入正式段卷，``segment_volumes.used_pages``
  只按好页净增，段文件账同时记录正式页/隔离页/撕裂页计数；
* 正式卷与隔离廊双卷分账，任何路径都不把撕裂页计入正式净页。

整批记账在**单个 SQLite 事务**内完成，并按库路径加进程级互斥锁，
保证左右两路并发上传同一撕裂页时账实不串、正式净页不双增。
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import asdict, dataclass

from walseg.store.repos import (
    JournalRepo,
    QuarantineRepo,
    SegmentRepo,
    IngestRepo,
    VolumeRepo,
    utc_now,
)
from walseg.store.sqlite_store import SqliteStore
from walseg.wal.magic_policy import (
    POLICY_ID,
    POLICY_PATH,
    TORN_MAGIC_CODE,
    policy_descriptor,
)
from walseg.wal.page_codec import summarize_records
from walseg.wal.segment_scan import scan_segment_bytes


class IngestQuotaError(Exception):
    """权威配额校验失败（在记账事务内判定，整批不落账）。"""


@dataclass(slots=True)
class IngestOutcome:
    job_key: str
    good_pages: int
    bad_pages: int
    state: str
    # —— walseg-01 口径账实字段（三面核对共用） ——
    policy_id: str = POLICY_ID
    policy_path: str = POLICY_PATH
    torn_magic_pages: int = 0
    formal_pages_added: int = 0
    quarantine_pages_added: int = 0
    duration_ms: float = 0.0

    def to_api(self) -> dict:
        return asdict(self)


# 每个数据库文件一把进程内互斥锁：串行化同库投喂的「配额复核 + 记账」。
_INGEST_LOCKS_GUARD = threading.Lock()
_INGEST_LOCKS: dict[str, threading.Lock] = {}


def ingest_lock_for(store: SqliteStore) -> threading.Lock:
    key = str(store.path.resolve())
    with _INGEST_LOCKS_GUARD:
        lock = _INGEST_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _INGEST_LOCKS[key] = lock
        return lock


class IngestPipeline:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store
        self.jobs = IngestRepo(store)
        self.volumes = VolumeRepo(store)
        self.segments = SegmentRepo(store)
        self.journal = JournalRepo(store)
        self.quarantine = QuarantineRepo(store)
        self.lock = ingest_lock_for(store)

    def run(
        self,
        operator_id: int,
        vol_key: str,
        source_name: str,
        raw: bytes,
        strict_crc: bool = True,
    ) -> IngestOutcome:
        volume = self.volumes.by_key(vol_key)
        if volume is None:
            raise ValueError("段卷不存在")
        volume_id = int(volume["id"])
        started = time.perf_counter()

        # 扫页是纯 CPU 只读阶段：魔数闸在 decode_page 最前面，撕裂页在 CRC/TLV
        # 之前即被拒，单页拒纳路径极短（压测轴的中位耗时由此保证）。
        rows = scan_segment_bytes(raw, strict_crc=strict_crc)

        good_rows: list = []
        bad_rows: list = []
        torn_count = 0
        max_epoch = 0
        max_lsn = 0
        for row in rows:
            if row.ok and row.page is not None and (
                row.magic is None or row.magic.get("ok")
            ):
                good_rows.append(row)
                header = row.page.header
                max_epoch = max(max_epoch, header.epoch)
                max_lsn = max(max_lsn, header.lsn)
            else:
                code = row.code or "UNKNOWN"
                if code == TORN_MAGIC_CODE or (row.magic and not row.magic.get("ok")):
                    code = TORN_MAGIC_CODE
                    torn_count += 1
                bad_rows.append((row, code))

        good = len(good_rows)
        bad = len(bad_rows)
        total_pages = good + bad
        job_key = f"ing-{secrets.token_hex(6)}"

        # 并发争用收敛点：同一库的整批记账串行化，事务内再做权威配额复核。
        with self.lock:
            with self.store.transaction() as conn:
                vol_row = conn.execute(
                    "SELECT id, used_pages, quota_pages FROM segment_volumes WHERE id = ?",
                    (volume_id,),
                ).fetchone()
                if vol_row is None:
                    raise ValueError("段卷不存在")
                used_pages = int(vol_row["used_pages"])
                quota_pages = int(vol_row["quota_pages"])
                # 正式卷只承戴好页；按好页净增做最终配额裁决。
                if used_pages + good > quota_pages:
                    raise IngestQuotaError(
                        f"段卷配额将超限：当前 {used_pages} + 合规好页 {good} > 配额 {quota_pages}"
                    )

                cur = conn.execute(
                    """
                    INSERT INTO ingest_jobs(
                        job_key, operator_id, volume_id, source_name, state, created_at
                    ) VALUES (?,?,?,?,'running',?)
                    """,
                    (job_key, operator_id, volume_id, source_name, utc_now()),
                )
                job_id = int(cur.lastrowid or 0)

                for row in good_rows:
                    preview = summarize_records(row.page.records)  # type: ignore[union-attr]
                    conn.execute(
                        """
                        INSERT INTO ingest_page_rows(
                            job_id, page_index, lsn, verdict, error_code, preview_json
                        ) VALUES (?,?,?,?,?,?)
                        """,
                        (
                            job_id,
                            row.index,
                            row.page.header.lsn,  # type: ignore[union-attr]
                            "accept",
                            None,
                            _json_dumps(preview),
                        ),
                    )

                for row, code in bad_rows:
                    conn.execute(
                        """
                        INSERT INTO ingest_page_rows(
                            job_id, page_index, lsn, verdict, error_code, preview_json
                        ) VALUES (?,?,?,?,?,?)
                        """,
                        (job_id, row.index, None, "reject", code, "[]"),
                    )
                    start = row.offset
                    chunk = raw[start : start + 512] if start + 512 <= len(raw) else raw[start:]
                    magic_actual = ""
                    if row.magic:
                        magic_actual = str(row.magic.get("actual_hex") or "")
                    conn.execute(
                        """
                        INSERT INTO quarantine_rows(
                            volume_id, page_index, error_code, raw_hex,
                            magic_actual, policy_id, created_at
                        ) VALUES (?,?,?,?,?,?,?)
                        """,
                        (
                            volume_id,
                            row.index,
                            code,
                            chunk.hex(),
                            magic_actual,
                            POLICY_ID if code == TORN_MAGIC_CODE else "",
                            utc_now(),
                        ),
                    )

                state = "done" if bad == 0 else "done_with_rejects"
                conn.execute(
                    """
                    UPDATE ingest_jobs
                    SET state = ?, good_pages = ?, bad_pages = ?, finished_at = ?
                    WHERE id = ?
                    """,
                    (state, good, bad, utc_now(), job_id),
                )

                # 正式卷净页账：只增合规好页——撕裂/任何坏页永不计入。
                conn.execute(
                    "UPDATE segment_volumes SET used_pages = used_pages + ? WHERE id = ?",
                    (good, volume_id),
                )

                # 每批次一个段文件台账行，段号卷内单调分配（不再借用 epoch）。
                seg_no_row = conn.execute(
                    "SELECT COALESCE(MAX(seg_no), 0) + 1 AS nxt "
                    "FROM segment_files WHERE volume_id = ?",
                    (volume_id,),
                ).fetchone()
                seg_no = int(seg_no_row["nxt"])
                formal_status = "formal" if bad == 0 else "mixed"
                conn.execute(
                    """
                    INSERT INTO segment_files(
                        volume_id, seg_no, epoch, path_label, byte_size, page_count,
                        formal_status, formal_page_count, quarantine_page_count,
                        torn_magic_count, policy_id
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        volume_id,
                        seg_no,
                        max_epoch or 1,
                        source_name,
                        len(raw),
                        total_pages,
                        formal_status,
                        good,
                        bad,
                        torn_count,
                        POLICY_ID if torn_count else "",
                    ),
                )

                # 日志册：保留既有 ingest 摘要格式，另为魔数撕裂落一条审计账。
                conn.execute(
                    """
                    INSERT INTO journal_entries(
                        volume_id, seg_no, lsn, action, detail, created_at
                    ) VALUES (?,?,?,?,?,?)
                    """,
                    (
                        volume_id,
                        max_epoch or 1,
                        max_lsn,
                        "ingest",
                        f"{source_name}:{good}/{total_pages}",
                        utc_now(),
                    ),
                )
                if torn_count:
                    detail = (
                        f"{source_name}: TORN_MAGIC x{torn_count} 精准剥离入隔离廊; "
                        f"合规好页 {good} 入正式卷; 口径={POLICY_PATH}({POLICY_ID})"
                    )
                    conn.execute(
                        """
                        INSERT INTO journal_entries(
                            volume_id, seg_no, lsn, action, detail, created_at
                        ) VALUES (?,?,?,?,?,?)
                        """,
                        (volume_id, max_epoch or 1, 0, "torn_magic_quarantine", detail, utc_now()),
                    )

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return IngestOutcome(
            job_key=job_key,
            good_pages=good,
            bad_pages=bad,
            state=state,
            policy_id=POLICY_ID,
            policy_path=POLICY_PATH,
            torn_magic_pages=torn_count,
            formal_pages_added=good,
            quarantine_pages_added=bad,
            duration_ms=round(elapsed_ms, 3),
        )

    def policy(self) -> dict:
        return policy_descriptor()


def _json_dumps(value: object) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)
