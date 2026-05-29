# ShadowBuyer 黑客松 AI 入口

最后更新：2026-05-26

这是所有 AI agent 进入本仓库后必须先读的文件。默认不要大批量扫描全仓库；先读最小入口，再按任务需要扩展上下文。

## 项目定位

ShadowBuyer 是一个 Bright Data 驱动的 Booking market transparency evidence agent，用于 Booking / 酒店市场透明度审计。

核心产品不是泛爬虫，也不是五天内要做的实时监控 SaaS。它把公共网页访问变成可复查的证据包：geo preflight、raw HTML、rendered screenshot、target crop、SHA-256、extraction provenance、manifest、report、claim boundary。

重要纠偏：源项目 `F:\booking` 已经支持价格、税费、费用展示、房态/库存、促销/Genius、取消政策、早餐、付款/预付条件、offer block hash、截图证据和 condition-equivalence gate。黑客松演示先聚焦“价格 + 税费透明度”这条最强主线，但不要把其他 Booking signals 讲成空泛未来想法。详见 `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`。

## 当前真实状态

- 测试：`101 passed, 2 warnings`。
- SG/US 离线 replay：`python scripts\replay_demo.py` 输出 `20/20` clean evidence captures；这是主证据，包含重复采样和 condition gate。
- Bright Data live smoke：`smoke-20260526T044328Z`。
- live geo preflight：通过，expected `US`，observed `US`。
- Booking live capture：dirty / timeout / blocked / geo-mismatched sample 口径下的 timeout sample，不能称为 clean evidence。
- 四国 single-sample live expansion probe：`audit-20260526T095232Z`，US/SG/GB/DE 每国 1 次，`4/4` geo passed，`4/4` clean evidence captures，HTML + screenshot + SHA-256/price integrity hash OK；这只是 live capability evidence，不是统计结论（`repeated_sampling_used=false`，`primary_p_value=null`）。
- Demo assets 已完成：
  - `demo/index.html`
  - `demo/shadowbuyer-cover.png`
  - `demo/ShadowBuyer_Hackathon_Deck.pptx`
  - `docs/VIDEO_SCRIPT.md`
  - `docs/JUDGE_FAQ.md`
  - `scripts/demo_all.py`
  - `scripts/final_submission_check.py`
- 仍待完成：
  - public GitHub repo
  - hosted demo URL
  - final recorded/uploaded video
  - 可选：更强的 clean live target

## 最小读取顺序

默认只读这些：

1. `AGENTS.md`
2. `docs/SACP_HANDOFF_PROTOCOL.md`
3. `docs/AI_START_HERE.md`
4. `docs/TASK_BOARD.md`
5. `docs/SUBMISSION_ASSETS.md`
6. `docs/TECHNICAL_GAPS.md`
7. 如需理解与 `F:\booking` 的关系，读 `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`

只有在具体实现或调试时才读代码。

## 默认不要扫描

- `.env`
- `artifacts/`
- `examples/`，除非任务需要 replay 证据细节
- `docs/archive/`
- `demo/archive/`
- 旧 PDF 和旧 preview
- `F:\booking`，除非用户明确要求和源项目对比；如果只是要理解已同步结论，先读 `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`

## 硬规则

- 不提交 `.env`。
- 不打印 Bright Data key、proxy password、完整 proxy username。
- 不伪造证据。
- 不把 dirty / timeout / blocked / geo-mismatched sample 写成 clean evidence。
- 不声称法律歧视、违法、平台级结论。
- 本轮黑客松不做完整实时监控系统。
- 不做大范围架构重构，除非用户明确要求。
- raw evidence 和 stored artifacts 保持 append-only。

## 推荐命令

```powershell
python scripts\check_brightdata_env.py
python scripts\check_ai_review_env.py
python -m compileall -q src scripts tools
python -m pytest -q
python scripts\replay_demo.py
```

Live smoke：

```powershell
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

四国 live probe：

```powershell
python scripts\run_live_audit.py --countries US,SG,GB,DE --repetitions 1 --max-workers 4 --disable-neo4j
```

展示策略：SG/US replay 是完整 clean evidence package 的主证据；四国 single-sample live expansion probe 用来证明 Bright Data 多出口 live 能力和 HTML + screenshot + SHA-256 证据链完整性，但不能当作统计显著性结论。
