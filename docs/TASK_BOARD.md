# ShadowBuyer 当前任务板

最后更新：2026-05-26

这是黑客松执行期的任务板。AI agent 默认读本文件即可知道哪些已完成、哪些仍需要人类确认。

## 状态说明

| 状态 | 含义 |
| --- | --- |
| Done | 已完成或已验证 |
| Ready | 可以立即执行 |
| Blocked | 需要用户决策、账号操作或外部平台 |
| Later | 提交关键路径之后再做 |

## P0 - 提交关键路径

| 任务 | 状态 | 产物 |
| --- | --- | --- |
| 官方赛道和项目叙事对齐 | Done | README + docs |
| AI 最小入口 | Done | `AGENTS.md`, `docs/AI_START_HERE.md` |
| SACP 新窗口交接协议 | Done | `docs/SACP_HANDOFF_PROTOCOL.md` |
| 项目框架文档 | Done | `docs/PROJECT_FRAMEWORK.md` |
| Bright Data 本地凭证配置 | Done | `.env`，已被 git ignore |
| Secret-safe env checker | Done | `scripts/check_brightdata_env.py` |
| US-only live smoke | Done | geo preflight passed; Booking capture dirty/unverified |
| Live smoke receipt | Done | `docs/TECHNICAL_GAPS.md` |
| SG/US replay 主证据 | Done | `20/20` clean captures; repeated sampling; condition gate |
| 四国 single-sample live probe | Done | `audit-20260526T095232Z`; US/SG/GB/DE `4/4` geo passed and `4/4` clean; not statistical conclusion |
| Repo-local live wrapper | Done | `python scripts\run_live_audit.py ...`，避免裸 module 命令串到 `F:\booking` |
| 评委 demo 页 | Done | `demo/index.html` |
| Cover image | Done | `demo/shadowbuyer-cover.png` |
| 6 页 slide deck | Done | `demo/ShadowBuyer_Hackathon_Deck.pptx` |
| 2-3 分钟视频脚本 | Done | `docs/VIDEO_SCRIPT.md` |
| 提交文案 | Done | `docs/SUBMISSION_ASSETS.md` |
| Booking 源系统能力对照 | Done | `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md` |
| 多维 Booking signals 叙事同步 | Done | docs + `demo/index.html` |
| 多维 Booking replay 输出 | Done | `src/shadowbuyer/demo_replay.py`, `tests/test_demo_replay.py` |
| 截图 AI reviewer 配置预留 | Done | `SCREENSHOT_AI_*`, `scripts/check_ai_review_env.py` |
| Final submission safety checker | Done | `scripts/final_submission_check.py` |
| Public GitHub repo | Blocked | 等用户确认发布 |
| Hosted demo URL | Blocked | 等 GitHub Pages / Netlify |
| 最终视频录制和上传 | Ready | 使用 `docs/VIDEO_SCRIPT.md` |

## P1 - 高价值补强

| 任务 | 状态 | 产物 |
| --- | --- | --- |
| One-command demo runner | Done | `scripts/demo_all.py` |
| Evidence auditor wrapper | Done | `scripts/final_submission_check.py` |
| Judge FAQ | Done | `docs/JUDGE_FAQ.md` |
| 更稳定的 clean live target | Ready | 先找稳定 public hotel/travel page |
| inventory / availability demo command | Ready | 源系统已有 `choice_inventory_audit.py`，可迁移成黑客松命令 |
| 截图 AI reviewer provider 选择 | Blocked | 等用户决定 API/provider；默认 disabled |
| 内部中文 status 页刷新 | Later | `demo/hackathon_status.html` |

## P2 - 暂缓

| 任务 | 状态 | 原因 |
| --- | --- | --- |
| 完整实时监控 SaaS | Later | 五天内会稀释主线 |
| 多国家 live x10 | Later | 四国 single-sample probe 已验证 live fan-out；x10 才是统计审计形态 |
| Neo4j 展示 | Later | 不是提交关键路径 |
| SERP discovery 扩展 | Later | 可作为 roadmap，不抢主线 |

## 下一步执行顺序

1. 录制视频。
2. 发布 public GitHub repo。
3. 托管 `demo/index.html`。
4. 上传 cover、deck、video、submission copy。
5. 如果还有时间，再补一个更稳定的 clean live capture。

## 停止规则

- 不提交 `.env`。
- 不打印 Bright Data secrets。
- 不把 dirty/timeout sample 写成 clean。
- 不声称法律歧视。
- 不在提交前做大范围架构重构。
