"""段文件顺序扫页。

walseg-01 口径（乙路径）：扫页是只读解码面，不上账；但每一页都必须带出
与投喂/段卷面一致的魔数判定与页型灯（lamp / promotable），撕裂魔数页
一律 ``red`` + ``promotable=False``，绝不允许在解码台亮可升格绿标。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from walseg.wal.constants import PAGE_SIZE
from walseg.wal.magic_policy import (
    TORN_MAGIC_CODE,
    check_page_magic,
    lamp_for_verdict,
    policy_descriptor,
)
from walseg.wal.page_codec import PageCodecError, WalPage, decode_page, summarize_records


@dataclass(slots=True)
class PageScanRow:
    index: int
    offset: int
    ok: bool
    code: str | None
    page: WalPage | None
    #: 魔数面判定（所有页都有；短页/撕裂页也带实际字节）。
    magic: dict | None = None


def scan_segment_bytes(data: bytes, strict_crc: bool = True) -> list[PageScanRow]:
    rows: list[PageScanRow] = []
    if not data:
        return rows
    if len(data) % PAGE_SIZE != 0:
        extra = len(data) % PAGE_SIZE
        data = data[: len(data) - extra]
    for index, offset in enumerate(range(0, len(data), PAGE_SIZE)):
        chunk = data[offset : offset + PAGE_SIZE]
        magic_verdict = check_page_magic(chunk)
        try:
            page = decode_page(chunk, strict_crc=strict_crc)
            rows.append(
                PageScanRow(
                    index=index,
                    offset=offset,
                    ok=True,
                    code=None,
                    page=page,
                    magic=magic_verdict.to_dict(),
                )
            )
        except PageCodecError as exc:
            # 魔数撕裂优先使用策略模块的结构化判定（即使异常码来自其它面，
            # 只要首四字节不符就以 TORN_MAGIC 口径点灯，三面同源）。
            code = exc.code
            magic_payload = magic_verdict.to_dict()
            if not magic_verdict.ok:
                code = TORN_MAGIC_CODE
            rows.append(
                PageScanRow(
                    index=index,
                    offset=offset,
                    ok=False,
                    code=code,
                    page=None,
                    magic=magic_payload,
                )
            )
    return rows


def scan_segment_file(path: Path, strict_crc: bool = True) -> list[PageScanRow]:
    return scan_segment_bytes(path.read_bytes(), strict_crc=strict_crc)


def _lamp_for_row(row: PageScanRow) -> str:
    if row.ok and row.page is not None and row.magic and row.magic.get("ok"):
        return "green"
    return "red"


def scan_to_api(rows: list[PageScanRow]) -> list[dict]:
    payload: list[dict] = []
    for row in rows:
        lamp = _lamp_for_row(row)
        if row.ok and row.page is not None:
            header = row.page.header
            magic = row.magic or {}
            payload.append(
                {
                    "index": row.index,
                    "offset": row.offset,
                    "ok": True,
                    "error_code": None,
                    "page_type": header.page_type,
                    "epoch": header.epoch,
                    "lsn": header.lsn,
                    "flags": header.flags,
                    "crc_ok": row.page.crc_ok,
                    "records": summarize_records(row.page.records),
                    # —— walseg-01 三面同源的解码页型灯 ——
                    "lamp": lamp,
                    "lamp_text": "齐套 · 可升格" if lamp == "green" else "不可升格",
                    "promotable": lamp == "green",
                    "torn_magic": False,
                    "magic": magic,
                    "verdict": "accept",
                }
            )
        else:
            magic = row.magic or {}
            torn = bool(magic and not magic.get("ok")) or row.code == TORN_MAGIC_CODE
            if torn:
                lamp_text = "魔数撕裂 · 禁升格 · 投喂时剥离入隔离廊"
            else:
                lamp_text = f"{row.code or 'UNKNOWN'} · 不可升格"
            payload.append(
                {
                    "index": row.index,
                    "offset": row.offset,
                    "ok": False,
                    "error_code": row.code,
                    "page_type": None,
                    "epoch": None,
                    "lsn": None,
                    "flags": None,
                    "crc_ok": False,
                    "records": [],
                    # —— walseg-01 三面同源的解码页型灯 ——
                    "lamp": lamp,
                    "lamp_text": lamp_text,
                    "promotable": False,
                    "torn_magic": torn,
                    "magic": magic,
                    "verdict": "reject",
                }
            )
    return payload


def build_replay_chain(rows: list[PageScanRow]) -> dict:
    """从扫页结果构造回放链：撕裂/畸形页一律排除在链外。

    返回链上页（仅整页解码齐套者，按页序）与被排除页清单，以及 LSN 是否
    单调。这样「魔数残了还升格」不会把垃圾 LSN 带进后续回放链。
    """
    chain: list[dict] = []
    excluded: list[dict] = []
    prev_lsn: int | None = None
    monotonic = True
    for row in rows:
        if row.ok and row.page is not None and row.magic and row.magic.get("ok"):
            lsn = int(row.page.header.lsn)
            if prev_lsn is not None and lsn < prev_lsn:
                monotonic = False
            prev_lsn = lsn
            chain.append(
                {
                    "index": row.index,
                    "offset": row.offset,
                    "epoch": int(row.page.header.epoch),
                    "lsn": lsn,
                    "page_type": int(row.page.header.page_type),
                }
            )
        else:
            excluded.append(
                {
                    "index": row.index,
                    "offset": row.offset,
                    "error_code": row.code,
                    "torn_magic": bool(
                        (row.magic and not row.magic.get("ok"))
                        or row.code == TORN_MAGIC_CODE
                    ),
                }
            )
    return {
        "chain": chain,
        "excluded": excluded,
        "chain_length": len(chain),
        "excluded_count": len(excluded),
        "lsn_monotonic": monotonic,
        "chain_intact": len(excluded) == 0 and monotonic,
        "head_lsn": chain[-1]["lsn"] if chain else None,
    }


def build_decode_report(data: bytes, strict_crc: bool = True) -> dict:
    """解码台完整报告：页灯 + 汇总 + 回放链 + 定调策略。"""
    rows = scan_segment_bytes(data, strict_crc=strict_crc)
    pages = scan_to_api(rows)
    torn = sum(1 for p in pages if p.get("torn_magic"))
    rejected = sum(1 for p in pages if not p["ok"])
    accepted = len(pages) - rejected
    return {
        "pages": pages,
        "summary": {
            "page_count": len(pages),
            "accepted_pages": accepted,
            "rejected_pages": rejected,
            "torn_magic_pages": torn,
            "magic_all_ok": torn == 0 and len(pages) > 0,
            "all_lamps_green": all(p["lamp"] == "green" for p in pages),
        },
        "replay": build_replay_chain(rows),
        "policy": policy_descriptor(),
    }
