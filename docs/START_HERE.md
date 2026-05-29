# ShadowBuyer 文档入口

最后更新：2026-05-26

本目录是 Bright Data Web Data UNLOCKED 黑客松的项目文档区。

AI agent 默认入口：

1. `../AGENTS.md`
2. `SACP_HANDOFF_PROTOCOL.md`
3. `AI_START_HERE.md`
4. `TASK_BOARD.md`
5. `SUBMISSION_ASSETS.md`
6. `TECHNICAL_GAPS.md`

人类快速读法：

1. `AI_START_HERE.md` - 当前状态和下一步
2. `SACP_HANDOFF_PROTOCOL.md` - 新窗口交接协议和启动 prompt
3. `PROJECT_FRAMEWORK.md` - 项目框架和架构
4. `TASK_BOARD.md` - 当前任务板
5. `SUBMISSION_ASSETS.md` - 提交材料
6. `NEXT_EXECUTION_PLAN.md` - 下一步执行计划
7. `VIDEO_SCRIPT.md` - 录屏脚本
8. `BOOKING_SOURCE_CAPABILITY_AUDIT.md` - 与 `F:\booking` 源系统的能力对照

## 当前状态

- Offline replay 可用：`python scripts\replay_demo.py`。
- Tests：`101 passed, 2 warnings`。
- `.env` 已本地配置并被 git ignore。
- Secret-safe checker 已完成：`python scripts\check_brightdata_env.py`。
- Live smoke 已运行：`smoke-20260526T044328Z`。
- US geo preflight passed。
- Booking live capture 是 dirty/unverified timeout，不是 clean evidence。
- SG/US replay 是主证据：`20/20` clean captures，重复采样，condition gate。
- 四国 live probe 已运行：`audit-20260526T095232Z`，US/SG/GB/DE 每国 1 次，`4/4` geo passed，`4/4` clean captures，HTML/screenshot/price integrity hash OK；这是 single-sample capability probe，不是统计结论（`repeated_sampling_used=false`，`primary_p_value=null`）。
- `demo/index.html`、cover、deck、video script 已完成。
- public GitHub repo、hosted URL、final video upload 仍待完成。
- 已确认 `F:\booking` 源系统支持多维 Booking signals：价格、税费、房态/库存、促销/Genius、取消/早餐/付款条件、截图、hash 和 condition gate。黑客松 demo 先主打价格/税费证据链。

## 活跃文档

| 文件 | 用途 |
| --- | --- |
| `SACP_HANDOFF_PROTOCOL.md` | 新窗口交接协议和启动 prompt |
| `AI_START_HERE.md` | AI 详细交接 |
| `TASK_BOARD.md` | 当前任务状态 |
| `NEXT_EXECUTION_PLAN.md` | 下一步执行 |
| `PROJECT_FRAMEWORK.md` | 项目架构 |
| `TECHNICAL_GAPS.md` | 技术风险和 live smoke receipt |
| `SUBMISSION_ASSETS.md` | 官方提交包 |
| `DEMO_RUNBOOK.md` | demo/录制流程 |
| `TECHNICAL_SHOWCASE.md` | 技术展示点 |
| `HACKATHON_STRATEGY.md` | 赛道和评委叙事 |
| `BOOKING_SOURCE_CAPABILITY_AUDIT.md` | 源系统能力对照和战略纠偏 |

## 归档区

- `docs/archive/`：旧计划和历史文档。
- `demo/archive/`：旧商业 demo、旧 PDF、旧 preview。

默认不要读归档区，除非用户明确要求追溯历史材料。

## 停止规则

- 不打印 Bright Data secrets。
- 不读取或提交 `.env`。
- 不伪造 clean evidence。
- 不把 dirty Booking smoke 描述为 clean capture。
- 不声称法律歧视或平台级结论。
- 不做完整实时监控 SaaS。
