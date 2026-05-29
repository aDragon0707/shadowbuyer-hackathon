# ShadowBuyer Demo Runbook

最后更新：2026-05-26

本文件用于录制黑客松视频或做现场演示。

## Demo 目标

展示 ShadowBuyer 是一个 Bright Data-powered AI evidence agent：它不是只抓价格行，而是把 live public hotel page 转成 replayable、screenshot-backed evidence package。

## 推荐演示模式

### Mode A - Replay First

默认用这个模式录制，因为它稳定、可复现、能展示完整 clean evidence chain。

命令：

```bash
python scripts\replay_demo.py
```

它证明：

- evidence package 格式存在
- manifest/report 可 replay
- captures、observations、price lenses、p-value、condition gate 可检查
- 20/20 clean replay captures

它不证明：

- 当天 fresh Booking clean capture
- 当天 Booking 价格差异

推荐说法：

> This is a replay of a stored evidence package. The same pipeline can run live
> through Bright Data; replay exists because audit systems need reproducibility.

### Mode B - Live Bright Data Proof

用它证明 Bright Data 当前账号和 live geo preflight 可用。

命令：

```powershell
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

当前已记录结果：

- `smoke-20260526T044328Z`
- US geo preflight passed
- Booking capture dirty/unverified timeout
- manifest/report 已写入本地 `artifacts/`

推荐说法：

> The live smoke proves the Bright Data route and US geo preflight. The Booking
> capture timed out and is correctly preserved as dirty evidence, so the full
> clean audit package is shown through replay.

### Mode C - Optional Stronger Live Target

只有在提交资产稳定后再做。

策略：

- 先找更稳定的 public hotel/travel page。
- 拿到 clean live HTML + screenshot 即可。
- 不急着跑 Booking multi-country x10。

## 2-3 分钟视频流程

详细台词见 `docs/VIDEO_SCRIPT.md`。

简版流程：

1. 打开 `demo/index.html`，讲问题。
2. 展示 Bright Data role 和 agent architecture。
3. 运行 `python scripts\replay_demo.py`。
4. 展示 manifest/report/evidence chain。
5. 展示 live smoke receipt：US geo preflight passed，Booking dirty timeout。
6. 收束到 hotel + regulator business value。

## 录制前 Checklist

- 关闭无关窗口。
- 不打开 `.env`。
- 不展示 Bright Data key、proxy password、完整 proxy username。
- 打开 `demo/index.html`。
- 打开终端到 `F:\shadowbuyer-hackathon`。
- 准备运行 `python scripts\replay_demo.py`。
- 准备展示 `docs/TECHNICAL_GAPS.md` 中 live smoke receipt。

## 不要说

- "We proved discrimination."
- "This is platform-wide."
- "The live run always works."
- "The replay is simulated."
- "The screenshot is optional."
