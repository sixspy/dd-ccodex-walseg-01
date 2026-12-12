"""切口 01 · 页型 0xa1 · walseg-01 / 样本 WS-TMG-01。

接线状态：已按乙路径定调接线——魔数四字节撕裂页在编码闸即判 TORN_MAGIC，
投喂时精准剥离进隔离廊持久化留证，同批合规页照常入正式段卷，解码页型灯
与段卷账实三面同源（walseg.wal.magic_policy）。
"""

CUT_ID = 1
PAGE_TYPE = 0xA1
SLUG = 'torn_magic'
TITLE = '页魔数被撕裂仍解析'
SYMPTOM = '页头魔数缺字节仍被段卷接纳'
H3_AXIS = "拒页 vs 隔离页卷"

#: 定调口径（与 magic_policy.POLICY_ID 对齐）。
POLICY_ID = "walseg-01.torn-magic.quarantine-strip.v1"
POLICY_PATH = "B_QUARANTINE_STRIP"

#: 三个必须同时满足终局的假绿面。
SURFACES = ("magic_gate", "segment_volume_ledger", "decode_page_lamp")


def wired() -> bool:
    # walseg-01：该切口已全链接线（码闸 / 投喂分账 / 解码灯 / 前端）。
    return True
