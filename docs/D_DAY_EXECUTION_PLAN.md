# ShadowBuyer D-Day 执行记录

日期：2026-05-26

黑客松已正式开始。本文件记录 D-Day 已完成事项和当前提交路径；下一步执行请优先读 `NEXT_EXECUTION_PLAN.md`。

## 当前主线

主叙事：

> ShadowBuyer is an AI audit agent that uses Bright Data to access live public
> hotel pages and produce screenshot-backed, replayable transparency evidence.

不要把项目讲成：

- 法律歧视判定工具
- 泛爬虫
- 五天内做完整实时监控 SaaS
- 保证 live web 永远可抓的系统

## 已完成

- `AGENTS.md`：AI 最小入口。
- `docs/AI_START_HERE.md`：AI 详细交接。
- `docs/TASK_BOARD.md`：当前任务板。
- `docs/SUBMISSION_ASSETS.md`：提交文案。
- `demo/index.html`：评委静态 demo。
- `demo/shadowbuyer-cover.png`：cover image。
- `demo/ShadowBuyer_Hackathon_Deck.pptx`：6 页 slide deck。
- `docs/VIDEO_SCRIPT.md`：2-3 分钟录屏脚本。
- `scripts/check_brightdata_env.py`：secret-safe env checker。

## Bright Data Live Proof

命令：

```bash
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

记录结果：

- experiment id：`smoke-20260526T044328Z`
- geo preflight：passed，expected `US`，observed `US`
- Bright Data path：REST API with active unblocker zone
- manifest：`artifacts\runs\smoke-20260526T044328Z\evidence_manifest_20260526T044533165239Z_f7c9a9d5.json`
- report：`artifacts\runs\smoke-20260526T044328Z\report_d4025b39-9904-4b94-8c95-5f2d284155be_20260526T044533195009Z.json`
- clean captures：`0`
- dirty/unverified captures：`1`
- 原因：Booking fetch 在 bounded smoke window 内 timeout

解释方式：

- 这是 live Bright Data proof。
- 这不是 clean Booking evidence。
- 完整 clean evidence-chain demo 用 `python scripts\replay_demo.py` 展示。

## 当前提交路径

1. 用 `docs/VIDEO_SCRIPT.md` 录制 2-3 分钟视频。
2. 用户确认后发布 public GitHub repo。
3. 托管 `demo/index.html`。
4. 上传 cover、deck、video、submission copy。
5. 如果时间允许，再补一个更稳定目标的 clean live capture。

## Definition Of Done

提交就绪意味着：

- 项目故事对齐官方 tracks。
- Bright Data 使用有 live proof。
- demo 可用 replay 或 live smoke 讲清。
- evidence package 可检查。
- 提交字段有完整草稿。
- 没有 secret 泄漏。
- claim boundary 明确。
