# Codex Worker Dispatch - 2026-05-26

本文给四个独立 Codex worker 使用。每个 worker 只执行自己的任务包，不能越界修改其他 worker 的文件。主控 Codex 最后统一验收、跑全量验证、处理冲突。

## 总控原则

- 项目根目录：`F:\shadowbuyer-hackathon`
- 不读取、打印、提交 `.env`
- 不扫描 `artifacts/`、`docs/archive/`、`demo/archive/`，除非主控明确要求
- 不把 dirty / timeout / blocked / geo-mismatched 样本写成 clean
- 不声称法律歧视、违法、lawsuit-ready、platform-wide conclusion
- 不把四国 single-sample probe 说成统计结论
- 代码命令必须避免串到 `F:\booking`：live CLI 文档统一写显式 `PYTHONPATH`
- 每个 worker 输出 concise receipt：改了什么、验证了什么、剩余风险

## 最新事实基线

- 当前 repo：`F:\shadowbuyer-hackathon`
- 当前测试基线：`95 passed, 2 warnings`
- SG/US replay：`20/20 clean`，重复采样，condition gate 有结果
- 四国 live probe：`audit-20260526T095232Z`
  - countries：`US, SG, GB, DE`
  - 每国 1 个样本
  - geo preflight：`4/4 passed`
  - clean evidence：`4/4`
  - HTML hash：`4/4`
  - screenshot hash：`4/4`
  - price integrity hash：`4/4`
  - repeated_sampling_used：`false`
  - primary_p_value：`null`
  - labels：`insufficient_data`, `promotion_disparity`, `conditions_disparity`
- 重要环境发现：裸跑 `python -m shadowbuyer.main` 在当前机器可能导入 `F:\booking\src\shadowbuyer`，必须显式设置：
  ```powershell
  $env:PYTHONPATH='F:\shadowbuyer-hackathon\src'
  ```

## 任务执行顺序

必须按顺序执行：

1. Worker 1：运行入口和导入安全
2. Worker 2：AI handoff / README 状态同步
3. Worker 3：提交包和录屏叙事同步
4. Worker 4：命名规范、术语一致性、最终轻量审查

原因：

- Worker 1 先修命令口径，否则后续文档会继续复制错误命令。
- Worker 2 同步项目入口，是其他 AI 的 source-of-truth。
- Worker 3 再同步面向评委/录屏材料，避免和入口文档抢事实。
- Worker 4 最后查命名和边界，作为文档一致性收口。

## Worker 1 Prompt - 运行入口和导入安全

```text
你是 Worker 1，负责 F:\shadowbuyer-hackathon 的“运行入口和导入安全”修复。

必须先读：
1. F:\shadowbuyer-hackathon\docs\SACP_HANDOFF_PROTOCOL.md
2. F:\shadowbuyer-hackathon\AGENTS.md
3. F:\shadowbuyer-hackathon\docs\NAMING_REVIEW_CN.md

任务目标：
确保文档和最小脚本都能避免裸 `python -m shadowbuyer.main` 串到 F:\booking。当前事实：在本机裸命令会导入 F:\booking\src\shadowbuyer；显式 `$env:PYTHONPATH='F:\shadowbuyer-hackathon\src'` 后才导入本仓库。

允许修改：
- scripts/ 下新增一个小 wrapper，例如 scripts/run_live_audit.py 或 scripts/run_shadowbuyer.py
- README.md 中 live 命令相关小节
- docs/DEMO_RUNBOOK.md 中 live 命令相关小节
- docs/API_KEY_STARTUP.md 中 live 命令相关小节

禁止修改：
- .env
- artifacts/
- docs/archive/
- demo/archive/
- examples/
- src/shadowbuyer/ 核心业务代码，除非你先证明 wrapper 无法解决
- Worker 2/3/4 的文档范围，不要改 AGENTS.md、AI_START_HERE.md、TASK_BOARD.md、SUBMISSION_ASSETS.md、VIDEO_SCRIPT.md、NAMING_REVIEW_CN.md

建议实现：
1. 优先新增一个 repo-local wrapper script，内部把 repo 的 src 插到 sys.path[0]，再调用 shadowbuyer.main.main()。
2. 文档命令优先改成 wrapper，例如：
   python scripts\run_live_audit.py --countries US,SG,GB,DE --repetitions 1 --max-workers 4 --disable-neo4j
3. 如果不新增 wrapper，就必须在文档中显式写 PowerShell 的 PYTHONPATH 命令。

验证命令：
- python -m compileall -q src scripts tools
- python scripts\run_live_audit.py --help  （如果你新增该 wrapper）
- python -c "import sys; sys.path.insert(0, r'F:\shadowbuyer-hackathon\src'); import shadowbuyer, pathlib; print(pathlib.Path(shadowbuyer.__file__).resolve())"

验收标准：
- 新入口不会导入 F:\booking
- README/DEMO_RUNBOOK/API_KEY_STARTUP 不再推荐裸 live CLI 作为首选
- 不触碰 secrets

反思博弈允许：
如果你认为 wrapper 文件名或实现不合适，可以在 receipt 里说明替代方案；但不要扩大到核心架构重构。

输出格式：
Receipt:
- Changed files:
- Verification:
- Risks:
- Next worker should know:
```

## Worker 2 Prompt - AI handoff / README 状态同步

```text
你是 Worker 2，负责 F:\shadowbuyer-hackathon 的 AI 入口和 README 状态同步。

执行前要求：
必须等 Worker 1 完成并阅读 Worker 1 的 receipt。若 Worker 1 新增 wrapper，使用它作为 live 命令标准。

必须先读：
1. F:\shadowbuyer-hackathon\docs\SACP_HANDOFF_PROTOCOL.md
2. F:\shadowbuyer-hackathon\AGENTS.md
3. F:\shadowbuyer-hackathon\docs\AI_START_HERE.md
4. F:\shadowbuyer-hackathon\docs\TASK_BOARD.md
5. F:\shadowbuyer-hackathon\docs\NAMING_REVIEW_CN.md

任务目标：
把项目入口状态同步到最新事实，但保持 claim boundary。当前最新事实：
- pytest：95 passed, 2 warnings
- SG/US replay：20/20 clean captures，重复采样，condition gate
- 四国 live probe：audit-20260526T095232Z，US/SG/GB/DE，每国 1 次，4/4 geo passed，4/4 clean captures，HTML/screenshot/price integrity hash OK
- 四国 probe 不是统计结论：repeated_sampling_used=false，primary_p_value=null
- live 命令需要避免串到 F:\booking，遵循 Worker 1 的入口方案

允许修改：
- README.md
- AGENTS.md
- docs/AI_START_HERE.md
- docs/TASK_BOARD.md
- docs/START_HERE.md
- docs/TECHNICAL_GAPS.md
- docs/PROJECT_FRAMEWORK.md 中状态/并发文字

禁止修改：
- src/
- scripts/
- tests/
- .env
- artifacts/
- docs/archive/
- demo/
- docs/SUBMISSION_ASSETS.md
- docs/VIDEO_SCRIPT.md
- docs/NAMING_REVIEW_CN.md

具体要求：
1. 把 `91 passed`、`93 passed` 改成当前 `95 passed, 2 warnings`，除非上下文明确是在说历史状态。
2. 把 `up to three workers` / `1-3-1` 的硬表述改成：默认保守 3 workers，hackathon country probe 可 fan out 到 4 workers；不要彻底删除历史架构语境。
3. 加入四国 single-sample live probe receipt，但必须写清不是统计结论。
4. 保留 SG/US replay 是主证据，不要让四国 probe 取代它。
5. 不声称法律歧视或平台级结论。

验证命令：
- rg -n "91 passed|93 passed|up to three|<= 3|max 3|1-3-1|python -m shadowbuyer.main" README.md AGENTS.md docs -S
- python -m compileall -q src scripts tools

验收标准：
- 入口文档和 README 对最新状态一致
- live 命令口径与 Worker 1 一致
- 四国 probe 的 single-sample boundary 明确

反思博弈允许：
如果某些 `1-3-1` 是历史架构名而非硬上限，可以保留但补一句“四国 probe 例外”；不要机械替换导致语义混乱。

输出格式：
Receipt:
- Changed files:
- Verification:
- Remaining stale references, if any:
- Next worker should know:
```

## Worker 3 Prompt - 提交包和录屏叙事同步

```text
你是 Worker 3，负责 F:\shadowbuyer-hackathon 的黑客松提交包和录屏叙事同步。

执行前要求：
必须等 Worker 1、Worker 2 完成并阅读他们的 receipts。不要改他们已经负责的入口状态文档，除非只修正明显矛盾并在 receipt 中说明。

必须先读：
1. F:\shadowbuyer-hackathon\docs\SUBMISSION_ASSETS.md
2. F:\shadowbuyer-hackathon\docs\VIDEO_SCRIPT.md
3. F:\shadowbuyer-hackathon\docs\SLIDE_DECK_OUTLINE.md
4. F:\shadowbuyer-hackathon\docs\NAMING_REVIEW_CN.md
5. Worker 1/2 receipts

任务目标：
把提交包和录屏脚本升级成“SG/US replay 主证据 + 四国 live expansion proof”的叙事，同时保持黑客松官方视角：Bright Data 是 sensing layer，ShadowBuyer 是 evidence agent，不是泛爬虫，不是完整实时监控 SaaS。

允许修改：
- docs/SUBMISSION_ASSETS.md
- docs/VIDEO_SCRIPT.md
- docs/SLIDE_DECK_OUTLINE.md
- docs/HACKATHON_STRATEGY.md
- docs/TECHNICAL_SHOWCASE.md
- demo/index.html 中文案小修，不改布局结构

禁止修改：
- README.md
- AGENTS.md
- docs/AI_START_HERE.md
- docs/TASK_BOARD.md
- src/
- scripts/
- tests/
- .env
- artifacts/
- examples/
- demo/archive/

具体要求：
1. 视频叙事加入一句：SG/US replay 是 repeated clean evidence；US/SG/GB/DE live probe 是 single-sample expansion proof。
2. 提交文案可以写 `four-country live expansion probe`，但必须带 `single-sample` 或 `not a statistical conclusion`。
3. 强调 Bright Data：geo preflight、country-targeted public web access、Web Unlocker REST path。
4. 保留 claim boundary：不写 legal discrimination、lawsuit-ready、platform-wide conclusion。
5. demo/index.html 如果改，只改文字，不引入新依赖，不改视觉大结构。

验证命令：
- rg -n "legal discrimination|lawsuit-ready|platform-wide|all countries|statistical conclusion|four-country|single-sample|Bright Data" docs demo/index.html -S
- python scripts\replay_demo.py

验收标准：
- 提交/录屏材料能解释两个证据层：replay 主证据 + live 四国扩展
- 没有过度声明
- 不触碰代码和 secrets

反思博弈允许：
如果你认为四国内容会稀释主线，可以调整为 footnote/technical proof，但不能删除主控指定的四国 probe receipt。

输出格式：
Receipt:
- Changed files:
- Verification:
- Storyline summary:
- Risks:
```

## Worker 4 Prompt - 命名规范、术语一致性、最终轻量审查

```text
你是 Worker 4，负责 F:\shadowbuyer-hackathon 的命名规范收尾和轻量一致性审查。

执行前要求：
必须等 Worker 1、2、3 都完成，并阅读三份 receipts。你是最后一个 worker，但不是最终验收者；主控 Codex 会在你之后跑全量验证。

必须先读：
1. F:\shadowbuyer-hackathon\docs\NAMING_REVIEW_CN.md
2. Worker 1/2/3 receipts
3. F:\shadowbuyer-hackathon\README.md
4. F:\shadowbuyer-hackathon\AGENTS.md
5. F:\shadowbuyer-hackathon\docs\SUBMISSION_ASSETS.md

任务目标：
检查并修正命名/术语不一致，让文档统一使用以下口径：
- `Booking market transparency evidence agent`
- `clean evidence`
- `dirty / timeout / blocked / geo-mismatched sample`
- `single-sample live expansion probe`
- `claim boundary`
- `HTML + screenshot + SHA-256`

允许修改：
- docs/NAMING_REVIEW_CN.md
- docs/PROJECT_BRIEF.md
- docs/PROJECT_FRAMEWORK.md 中命名/术语小修
- README.md、AGENTS.md、docs/SUBMISSION_ASSETS.md 中仅限术语小修，不改状态事实

禁止修改：
- src/
- scripts/
- tests/
- .env
- artifacts/
- examples/
- demo/index.html
- Worker 1/2/3 已完成的实质内容，除非是术语明显冲突

检查重点：
1. 不要出现 `proof of discrimination`、`legal violation`、`lawsuit-ready`。
2. 不要把四国 probe 写成 repeated sampling 或 statistical significance。
3. 不要把 `success` 当成 `clean evidence` 的同义词；必须区分截图/哈希/geo 是否完整。
4. 命名文档中中文解释要能指导新 Codex 和非技术评委理解。

验证命令：
- rg -n "proof of discrimination|legal violation|lawsuit-ready|platform-wide conclusion|all countries|repeated four-country|statistically significant four|success evidence" README.md AGENTS.md docs demo/index.html -S
- rg -n "single-sample live expansion probe|clean evidence|claim boundary|SHA-256|Booking market transparency evidence agent" README.md AGENTS.md docs -S

验收标准：
- 术语一致
- 禁止表达没有新增
- 命名规范文档反映最终口径

反思博弈允许：
如果你发现前面 worker 引入过度声明，你可以局部修正并在 receipt 里点名；但不要扩大到重写提交包。

输出格式：
Receipt:
- Changed files:
- Verification:
- Terminology decisions:
- Issues for main controller:
```

## 主控 Codex 最终验收流程

四个 worker 完成后，由主控执行：

```powershell
$env:PYTHONPATH='F:\shadowbuyer-hackathon\src'
python -m compileall -q src scripts tools
python -m pytest -q
python scripts\check_brightdata_env.py
python scripts\check_ai_review_env.py
python scripts\replay_demo.py
rg -n "legal discrimination|lawsuit-ready|platform-wide conclusion|statistically significant four|all countries" README.md AGENTS.md docs demo/index.html -S
rg -n "91 passed|93 passed|up to three|<= 3|max 3|python -m shadowbuyer.main" README.md AGENTS.md docs -S
```

主控验收标准：

- 全量测试通过
- readiness checks 不打印 secrets
- replay 仍是 `20/20 clean`
- 文档不再把旧状态当最新状态
- live 命令不会引导用户串到 `F:\booking`
- 四国 probe 表达为 single-sample live proof，不是统计结论

## 主控保留权

如果 worker 之间发生冲突，主控按以下优先级裁决：

1. 用户最新明确命令
2. SACP handoff
3. `AGENTS.md`
4. `docs/AI_START_HERE.md`
5. `docs/NAMING_REVIEW_CN.md`
6. worker receipts

主控可以拒绝任何过度声明、secret 风险、证据污染、跨文件越界或大范围重构。
