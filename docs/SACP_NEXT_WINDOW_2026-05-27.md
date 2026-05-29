# ShadowBuyer SACP Next Window Handoff

最后更新：2026-05-27 Asia/Shanghai

本文给下一个 Codex 窗口使用。它是当前窗口的紧凑交接协议，不是完整项目介绍。目标是避免新窗口重读全仓库、重扫 `F:\booking`、误碰 `.env`，并把黑客松提交前的最后收口做完。

## S - 当前真实状态

### 项目定位

ShadowBuyer 是一个 Bright Data-powered Booking market transparency evidence agent。

它不是泛爬虫，不是完整实时监控 SaaS。它把 country-targeted live public web access 转成可复查证据包：

- geo preflight
- raw HTML
- rendered screenshot
- target crop
- SHA-256 hashes
- structural DOM hashes
- extraction provenance
- manifest / report
- claim boundary

### 最新验证基线

当前最新本地验证结果：

```text
python -m compileall -q src scripts tools  passed
python -m pytest -q                          101 passed, 2 warnings
python scripts\demo_all.py                   passed
python scripts\replay_demo.py                20/20 clean SG/US replay
```

已知 pytest warnings：

- `PytestConfigWarning: Unknown config option: asyncio_mode`
- SciPy identical-groups precision warning in stats test

这两个 warning 是当前已知状态，不是当前提交阻断项。

### 两层证据

主证据：SG/US replay

- `20/20` clean captures
- repeated sampling
- target-block crops
- price / tax-fee / condition lenses
- condition gate blocked on `taxes_fees_included_excluded`
- primary p-value: `1.593791168806624e-05`

Live 能力证明：四国 single-sample live expansion proof

- experiment id: `audit-20260526T095232Z`
- countries: `US, SG, GB, DE`
- 每国 1 个样本
- `4/4` geo preflight passed
- `4/4` clean HTML + screenshot captures
- HTML hash / screenshot hash / price integrity hash OK
- `repeated_sampling_used=false`
- `primary_p_value=null`

必须明确：四国 probe 是 live capability proof，不是统计结论。

### 五个高杠杆优化状态

1. One-command demo runner
   - 已新增：`scripts/demo_all.py`
   - 默认只跑 secret-safe readiness checks + replay，不触发 live Booking。
   - 可选 live：`python scripts\demo_all.py --include-live`

2. Judge FAQ / Claim Boundary
   - 已新增：`docs/JUDGE_FAQ.md`
   - 解释 why not scraper、Bright Data role、replay 主证据、四国 probe 边界、商业价值。

3. Demo 页面 Two Evidence Layers
   - 已更新：`demo/index.html`
   - 页面已通过 Playwright 检查，截图产物：`demo/shadowbuyer-demo-check.png`
   - 关键可见文案：`Two evidence layers`、`20/20`、`4/4`、`Controlled agent fan-out`

4. 150 秒录屏脚本
   - 已更新：`docs/VIDEO_SCRIPT.md`
   - 建议录本机电脑：浏览器打开 `demo/index.html`，终端运行 `python scripts\demo_all.py`
   - 不建议最终录屏现场跑 live，除非愿意接受 timeout/dirty 风险并诚实保留。

5. README 顶部 Bright Data 评委记忆点
   - 已更新：`README.md`
   - 新增 `Why Bright Data Wins Here`
   - 更新 quickstart：`python scripts\demo_all.py`

## A - 权威顺序

冲突时按以下顺序裁决：

1. 用户在新窗口的最新明确命令
2. 本文 `docs\SACP_NEXT_WINDOW_2026-05-27.md`
3. `docs\SACP_HANDOFF_PROTOCOL.md`
4. `AGENTS.md`
5. `docs\AI_START_HERE.md`
6. `docs\NAMING_REVIEW_CN.md`
7. `docs\CODEX_WORKER_DISPATCH_2026-05-26.md`
8. 历史 archive 只作参考，不覆盖当前状态

如果其他文档仍写 `91 passed`、`93 passed`、`95 passed` 或 `97 passed`，默认视为 historical/stale，除非重新运行测试得到不同结果。

## C - 约束和禁止事项

绝对不要做：

- 不读取、打印、提交 `.env`
- 不打印 Bright Data API key、proxy password、完整 proxy username
- 不默认扫描 `artifacts/`
- 不扫描 `docs/archive/` 或 `demo/archive/`，除非用户明确要求
- 不默认扫描 `F:\booking`
- 不把 dirty / timeout / blocked / geo-mismatched 样本写成 clean
- 不声称 legal discrimination、违法、lawsuit-ready、platform-wide conclusion
- 不把四国 single-sample probe 写成 statistically significant
- 不临时转完整 SaaS
- 不在提交前做大范围架构重构
- 不修改 raw evidence 或 examples 里的证据 JSON

可以安全说：

- Bright Data-powered Booking market transparency evidence agent
- screenshot-backed public-web audit
- country-targeted evidence package
- replayable audit artifact
- single-sample live expansion proof
- bounded consumer-facing transparency evidence

## P - 下一步行动

新窗口最推荐的执行顺序：

1. 最小状态确认
   - 只读本文、`AGENTS.md`、`docs\AI_START_HERE.md`、`docs\TASK_BOARD.md`
   - 不要大规模扫描仓库

2. 复验五个高杠杆优化
   - `scripts/demo_all.py`
   - `docs/JUDGE_FAQ.md`
   - `demo/index.html`
   - `docs/VIDEO_SCRIPT.md`
   - `README.md`

3. 运行最终验证
   ```powershell
   $env:PYTHONPATH='F:\shadowbuyer-hackathon\src'
   python -m compileall -q src scripts tools
   python -m pytest -q
   python scripts\check_brightdata_env.py
   python scripts\check_ai_review_env.py
   python scripts\demo_all.py
   python scripts\replay_demo.py
   python scripts\run_live_audit.py --help
   ```

4. 文档风险 grep
   ```powershell
   rg -n "91 tests|91 passed|93 passed|95 passed|97 passed|python -m shadowbuyer.main|statistically significant four|lawsuit-ready|all countries|platform-wide conclusion" README.md AGENTS.md docs demo/index.html scripts tests -S
   ```

   命中裁决规则：
   - archive / dispatch prompt / naming review / explicit "do not say" 语境可接受
   - README、demo、submission、video 中的最新状态若仍把旧状态当当前状态，必须修

5. 录屏准备
   - 浏览器打开 `F:\shadowbuyer-hackathon\demo\index.html`
   - 终端打开 `F:\shadowbuyer-hackathon`
   - 运行 `python scripts\demo_all.py`
   - 按 `docs\VIDEO_SCRIPT.md` 录 150 秒
   - 不显示 `.env`、Bright Data 后台、API key、账号页面

6. 用户确认后才做外部发布
   - public GitHub repo
   - hosted demo URL
   - video upload
   - lablab submission

## 录屏建议

录用户本机电脑，最可信也最稳。

推荐画面：

1. Chrome/Edge 打开 `demo/index.html`
2. 终端放大字体，当前目录 `F:\shadowbuyer-hackathon`
3. 跑：
   ```powershell
   python scripts\demo_all.py
   ```
4. 展示页面中的 `Two evidence layers`
5. 口播只强调：
   - main evidence: SG/US `20/20 clean` replay
   - live proof: US/SG/GB/DE single-sample `4/4 clean`
   - Bright Data is the sensing layer
   - ShadowBuyer produces evidence, not disposable scrape rows

不要现场跑 `--include-live`，除非用户明确要赌 live 行为。

## 当前风险

- 工作树很脏，有大量历史删除、未跟踪 docs/demo 文件。不要随手 revert。
- `.env.example`、`src/shadowbuyer/agents/worker.py`、`scripts/make_due_diligence_report.py` 等也显示已修改，可能来自之前窗口或用户改动。新窗口不要无关处理。
- `demo/shadowbuyer-demo-check.png` 是 Playwright 验证截图，可以保留或最终提交前按需要决定。
- `docs/archive/...` 仍有旧命令和旧测试数，按 archive 处理，不代表当前状态。

## 新窗口接手后的第一句话

请用中文简短汇报：

- 已读本文和最小入口
- 当前判断：五个高杠杆优化已实现，下一步是复验和录屏/提交收口
- 不会读取 `.env`
- 不会把四国 probe 写成统计结论
