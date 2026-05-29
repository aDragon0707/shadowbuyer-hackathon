# ShadowBuyer AI 接力入口

最后更新：2026-05-26

这是给 Codex、Claude 和其他 AI agent 的详细交接文档。进入仓库后先读根目录 `AGENTS.md`，再读本文件。

## 一句话

ShadowBuyer 是一个 Bright Data 驱动的 live web evidence agent，把 Booking / 公共酒店页面转成可 replay、带截图锚点的审计证据包，服务酒店 revenue team 和透明度审查者。

## 战略方向

当前黑客松打法是 Bright Data-first：

- 展示通过 Bright Data 访问 live public web。
- 展示 geo preflight 和 dirty-sample discipline。
- 展示 clean replay evidence package。
- 避免法律过度声明。
- 清楚讲酒店 + 监管透明度价值。

不要转向完整实时监控 SaaS。Monitoring 只作为 roadmap：每次 evidence package 以后可以变成 scheduled checkpoint。

关键纠偏：

- `F:\booking` 源系统已经不是简单 OTA 比价脚本。
- 已实现或已有工具支撑的 Booking signals 包括价格、税费、费用展示、房态/库存、促销/Genius、取消政策、早餐、付款/预付条件、offer block hash、截图证据和 condition-equivalence gate。
- 黑客松提交包应表达为“Booking market transparency evidence agent”。
- 当前 demo 聚焦 price / fee transparency，是为了录屏和评委理解，不代表系统只能审计价格。
- 源系统能力对照见 `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`。

## 官方黑客松对齐

官方页面：

<https://lablab.ai/ai-hackathons/brightdata-ai-agents-web-data-hackathon>

赛道表达：

- Primary：`UNLOCKED - AGENT`
- Secondary：`UNLOCKED - INTELLIGENCE`
- Secondary：`UNLOCKED - INFRASTRUCTURE`

Bright Data 是 sensing layer：Web Unlocker REST、geo preflight、country-targeted public-web access。

## 当前资产

已完成：

- `demo/index.html` - 评委看的静态 demo 页
- `demo/shadowbuyer-cover.png` - cover image
- `demo/ShadowBuyer_Hackathon_Deck.pptx` - 6 页 slide deck
- `docs/VIDEO_SCRIPT.md` - 2-3 分钟录屏脚本
- `docs/JUDGE_FAQ.md` - 评委 FAQ 和 claim boundary
- `docs/SUBMISSION_ASSETS.md` - 提交文案和 checklist
- `scripts/check_brightdata_env.py` - secret-safe readiness check
- `scripts/demo_all.py` - replay-first one-command demo runner
- `scripts/final_submission_check.py` - final submission asset and claim-boundary check
- `scripts/replay_demo.py` - offline replay command

内部材料：

- `demo/hackathon_status.html` - 中文内部状态页

归档区：

- `docs/archive/`
- `demo/archive/`

## 当前技术状态

验证结果：

```text
python -m compileall -q src scripts tools  passed
python -m pytest -q                          101 passed, 2 warnings
python scripts\replay_demo.py                SG/US 20/20 clean replay captures + Booking signal lenses + condition gate
python scripts\check_brightdata_env.py       REST Unlocker ready, no secret values printed
python scripts\check_ai_review_env.py        screenshot AI disabled, no secret values printed
```

Live smoke：

```text
experiment_id: smoke-20260526T044328Z
country: US
geo preflight: expected US, observed US
Bright Data path: REST API with active unblocker zone
Booking capture: timeout, dirty/unverified
clean evidence count: 0
failed/unverified count: 1
```

不要把这次 smoke 描述成 clean Booking evidence。它是 Bright Data live proof + preserved dirty sample。

Four-country live probe：

```text
experiment_id: audit-20260526T095232Z
countries: US, SG, GB, DE
sampling: one capture per country
geo preflight: 4/4 passed
clean evidence count: 4/4
integrity: HTML, screenshot, and price integrity hashes OK
repeated_sampling_used: false
primary_p_value: null
```

这次四国 probe 是 live capability evidence，不是统计结论。录屏和提交叙事仍以 SG/US replay 的 `20/20` clean repeated-sampling evidence package 为主证据。

## 下一步优先级

1. 用 `docs/VIDEO_SCRIPT.md` 录 2-3 分钟视频。
2. 用户确认后发布 public GitHub repo。
3. 用 GitHub Pages 或 Netlify 托管 `demo/index.html`。
4. 把 cover、PPTX、视频、submission copy 上传到 lablab。
5. 如果时间够，补一个更稳定目标的 clean live capture。

## 文件地图

| 路径 | 用途 |
| --- | --- |
| `AGENTS.md` | AI canonical entry |
| `docs/SACP_HANDOFF_PROTOCOL.md` | 新窗口 SACP 交接协议和启动 prompt |
| `docs/AI_START_HERE.md` | AI 详细交接 |
| `docs/TASK_BOARD.md` | 当前任务板 |
| `docs/SUBMISSION_ASSETS.md` | 官方提交包 |
| `docs/TECHNICAL_GAPS.md` | 风险、live smoke receipt、技术缺口 |
| `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md` | `F:\booking` 源系统能力对照 |
| `demo/index.html` | 评委 demo |
| `demo/ShadowBuyer_Hackathon_Deck.pptx` | slide deck |
| `src/shadowbuyer/main.py` | CLI 和 smoke/live run 入口 |
| `src/shadowbuyer/net/unlocker.py` | Bright Data client |
| `src/shadowbuyer/storage/evidence.py` | artifact persistence |

## 默认不要读

- `artifacts/`，除非验证 run receipt
- `examples/`，除非需要 replay 细节
- `docs/archive/`
- `demo/archive/`
- 旧 PDF 输出
- `.env`

## 声明边界

可以说：

- bounded transparency evidence
- screenshot-backed public-web audit
- country-targeted evidence package
- replayable audit artifact

不要说：

- legal discrimination
- lawsuit-ready proof
- guaranteed real-time access
- platform-wide conclusion
- all hotels / all countries
