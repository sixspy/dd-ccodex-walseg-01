# WAL 段实验室 · walseg

## 所属领域

- **领域**：系统与存储
- **子方向**：畸形字节流对抗编解码
- **场景**：数据库 WAL 段文件（512 字节定长页、TLV 变长记录、页脚 CRC）

## 一键起栈

```bash
docker compose up -d --build
```

浏览器访问 `http://127.0.0.1:15411/`。

环境变量：`WALSEG_DB` 默认 `data/walseg.sqlite`（容器内为 `/data/walseg.sqlite`）。

## 开发自检

```bash
set PYTHONPATH=backend
set WALSEG_DB=data/walseg.sqlite
set WALSEG_FIXTURES=fixtures
uvicorn walseg.app:app --port 15411
pytest -q
python scripts/count_loc.py
```

## 登录

- 账号：`walseg01`
- 密码：`walseg01`

## 主链路

段卷列表 → 字节投喂 → TLV 解码预览 → 回放日志册。页级畸形由编解码层拒收或隔离，正式段与隔离廊分册记账。

## walseg-01 定调：残缺页头魔数（样本 WS-TMG-01）

**选定口径为乙路径 `B_QUARANTINE_STRIP`（定调后全链一致，不再混用）**：

- 512 字节定长页的页头魔数 `WSEG` 四字节任一残缺/不符（含两字节被撕）即判 `TORN_MAGIC`，
  该页**绝不净增正式段卷**；魔数闸先于 CRC/TLV，且不受「严检 CRC」开关影响。
- 撕裂页被精准剥离，整页 hex + 实际魔数 + 策略版本持久化进**隔离廊**留证；
  同批魔数与布局完备的合规页照常写入正式段卷，`used_pages` 只按好页递增，双卷分账。
- 三面同源：页魔数校验面（`wal/magic_policy.py` + `page_codec`）、
  段卷列表/账实面（`ingest/pipeline.py` + `store` + `segment_deck.js`）、
  解码页型灯（`segment_scan` + `/api/decode/preview` + `decode_bench.js`，
  撕裂页恒红灯、`promotable=false`，且不进回放链）。
- 策略声明接口：`GET /api/policy/torn-magic`（需登录）；切口登记见
  `/api/slotbook/faults` 的 `torn_magic`（已接线）。

运行实证（50 项真实服务核对 + 28 项 jsdom 界面核对 + 25 项 pytest 全绿）：

```bash
PYTHONPATH=backend pytest -q
python scripts/verify_walseg_01.py          # 自起 uvicorn：争用/洪灌/中位耗时/账实对账
```

报告与证据：`reports/walseg-01-VERIFICATION.md`、
`reports/walseg-01-runtime-evidence.json`、`reports/walseg-01-ui-evidence.json`。
值班预算：单页拒纳端到端中位 ≤ 50 ms（最终实测：tmpfs 约 2.9 ms；
/workspace 的 9p 挂载约 19.1 ms；pytest 25 项全绿、实证台 50 项全过、jsdom 界面 28 项全过）。
