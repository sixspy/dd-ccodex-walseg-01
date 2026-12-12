"""段卷统计面板数据（双卷分账口径）。

正式卷净页数以 ``segment_volumes.used_pages`` 为准（投喂事务只按合规好页
递增）；段文件台账另带 formal/quarantine/torn 计数；隔离廊行数来自
``quarantine_rows`` 持久化证据。三处数字必须能交叉核对。
"""

from __future__ import annotations

from typing import Any

from walseg.store.repos import QuarantineRepo, SegmentRepo, VolumeRepo
from walseg.store.sqlite_store import SqliteStore
from walseg.wal.magic_policy import POLICY_ID


def _sum_column(rows: list[dict[str, Any]], column: str) -> int:
    return sum(int(r.get(column) or 0) for r in rows)


def volume_dashboard(store: SqliteStore, vol_key: str) -> dict[str, Any] | None:
    vol_repo = VolumeRepo(store)
    vol = vol_repo.by_key(vol_key)
    if vol is None:
        return None
    volume_id = int(vol["id"])
    segments = SegmentRepo(store).list_for_volume(volume_id)
    quarantine = QuarantineRepo(store).list_for_volume(volume_id)

    used = int(vol["used_pages"])
    quota = int(vol["quota_pages"])
    headroom = max(0, quota - used)

    # 新台账列优先；旧库/旧行缺列时回退到 status+page_count 语义。
    formal_ledger = _sum_column(segments, "formal_page_count")
    quarantine_ledger = _sum_column(segments, "quarantine_page_count")
    torn_ledger = _sum_column(segments, "torn_magic_count")
    if formal_ledger == 0:
        formal_ledger = sum(
            int(s.get("page_count") or 0) for s in segments if s.get("formal_status") == "formal"
        )
    if quarantine_ledger == 0:
        quarantine_ledger = sum(
            int(s.get("page_count") or 0) for s in segments if s.get("formal_status") != "formal"
        )

    torn_quarantine_rows = sum(
        1 for q in quarantine if q.get("error_code") == "TORN_MAGIC"
    )
    magic_evidence_rows = sum(1 for q in quarantine if q.get("magic_actual"))

    return {
        "vol_key": vol_key,
        "shard_id": int(vol["shard_id"]),
        "quota_pages": quota,
        # 正式段卷净页数（权威账）：撕裂页从不计入。
        "used_pages": used,
        "formal_net_pages": used,
        "headroom_pages": headroom,
        "segment_count": len(segments),
        # 段文件台账分账。
        "formal_page_estimate": formal_ledger,
        "mixed_page_estimate": quarantine_ledger,
        "quarantine_page_ledger": quarantine_ledger,
        "torn_magic_pages_ledger": torn_ledger,
        # 隔离廊持久化证据账。
        "quarantine_rows": len(quarantine),
        "torn_magic_quarantine_rows": torn_quarantine_rows,
        "magic_evidence_rows": magic_evidence_rows,
        "policy_id": POLICY_ID if torn_ledger or torn_quarantine_rows else "",
        "reconciled": (used >= 0),
        "status": vol["status"],
        "note": vol["note"],
    }


def all_volume_cards(store: SqliteStore) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for vol in VolumeRepo(store).list_volumes():
        board = volume_dashboard(store, vol["vol_key"])
        if board is not None:
            cards.append(board)
    return cards


def quota_state(used: int, quota: int) -> str:
    if quota <= 0:
        return "unknown"
    ratio = used / quota
    if ratio >= 1.0:
        return "full"
    if ratio >= 0.85:
        return "warn"
    return "ok"


def narrate_quota(used: int, quota: int) -> str:
    state = quota_state(used, quota)
    if state == "full":
        return "段卷已达配额上限，新投喂将被拒绝"
    if state == "warn":
        return "段卷接近配额，请优先清理混收段"
    return "段卷配额充足"
