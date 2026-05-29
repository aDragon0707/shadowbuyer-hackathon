# ShadowBuyer SACP Handoff Protocol

最后更新：2026-05-26

本文是给下一个 Codex / Claude / Cursor / Gemini CLI 的完整交接协议。它不是普通项目介绍，而是新窗口启动后的操作协议：先读什么、相信什么、不要碰什么、怎么验证、什么时候停。

## 0. 协议定义

这里的 SACP 采用本项目约定：

```text
S = State：当前真实状态
A = Authority：信息优先级和决策来源
C = Constraints：硬边界、禁止事项、风险
P = Plan + Proof：下一步行动和验证证据
```

配合 Agent Chassis 的 Receipt Chain：

```text
long context -> compact receipt -> focused task -> audit receipt -> next handoff
```

目标是让新 agent 不需要重读全仓库、不需要重扫 `F:\booking`，就能安全接力。

## 1. S - State 当前真实状态

### 项目定位

ShadowBuyer 是一个 Bright Data-powered Booking market transparency evidence agent。

它不是泛爬虫，不是五天内要做的完整实时监控 SaaS。它把 live public web access 转成可复查证据包：

- Bright Data geo preflight
- raw HTML
- rendered screenshot
- target-offer crop
- structural DOM hashes
- extraction provenance
- price integrity hash
- manifest / report
- claim boundary

### 当前已完成

- `.env` 已本地配置，且被 git ignore。
- Bright Data REST Web Unlocker readiness check 已完成。
- live smoke 已跑：
  - experiment id: `smoke-20260526T044328Z`
  - US geo preflight passed
  - Booking capture dirty/unverified timeout
- replay package 可用：
  - `20/20` clean captures
  - `20` target-block crops
  - SG / US
  - p-value: `1.593791168806624e-05`
  - condition gate blocked on taxes/fees inclusion/exclusion
- 多维 Booking replay 输出已接入：
  - displayed price
  - gross estimate
  - base estimate
  - tax/fee status
  - cancellation policy
  - breakfast
  - promotion label
  - price basis
- 截图 AI reviewer 已预留配置：
  - `SCREENSHOT_AI_ENABLED`
  - `SCREENSHOT_AI_PROVIDER`
  - `SCREENSHOT_AI_MODEL`
  - `SCREENSHOT_AI_BASE_URL`
  - `SCREENSHOT_AI_API_KEY`
  - 默认 disabled
- 当前最新验证：
  - `python -m compileall -q src scripts tools` passed
  - `python -m pytest -q` -> `101 passed, 2 warnings`
  - `python scripts\check_brightdata_env.py` -> REST Unlocker ready, secrets redacted
  - `python scripts\check_ai_review_env.py` -> disabled, secrets redacted
  - `python scripts\replay_demo.py` -> 20/20 clean + Booking signal lenses
- 四国 single-sample live expansion probe 已完成：
  - experiment id: `audit-20260526T095232Z`
  - countries: `US, SG, GB, DE`
  - sampling: 每国 1 个样本
  - geo preflight: `4/4 passed`
  - clean evidence: `4/4`
  - HTML hash: `4/4`
  - screenshot hash: `4/4`
  - price integrity hash: `4/4`
  - repeated_sampling_used: `false`
  - primary_p_value: `null`
  - interpretation: single-sample live expansion proof/probe, not a statistical conclusion

### 当前资产

- `demo/index.html`：评委静态 demo 页。
- `demo/shadowbuyer-cover.png`：cover image。
- `demo/ShadowBuyer_Hackathon_Deck.pptx`：6 页 deck。
- `docs/VIDEO_SCRIPT.md`：2-3 分钟视频脚本。
- `docs/SUBMISSION_ASSETS.md`：提交文案。
- `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`：`F:\booking` 源系统能力对照。
- `docs/TASK_BOARD.md`：当前任务状态。

### 仍未完成

- public GitHub repo：等用户确认发布。
- hosted demo URL：等 GitHub Pages / Netlify。
- final video recording/upload：用户录制或授权后执行。
- inventory / availability demo command：源系统已有 `F:\booking\tools\choice_inventory_audit.py`，但尚未迁成黑客松 repo 的一键命令。
- screenshot AI reviewer provider：等用户决定 API/provider；默认 disabled。

## 2. A - Authority 信息优先级

遇到冲突时按这个顺序判断：

1. 用户在当前新窗口的最新明确命令。
2. `docs\SACP_HANDOFF_PROTOCOL.md`。
3. 根目录 `AGENTS.md`。
4. `docs\AI_START_HERE.md`。
5. `docs\TASK_BOARD.md`。
6. `docs\BOOKING_SOURCE_CAPABILITY_AUDIT.md`。
7. `docs\TECHNICAL_GAPS.md`、`docs\DEMO_RUNBOOK.md`、`docs\SUBMISSION_ASSETS.md`。
8. 归档文档只作历史参考，不覆盖当前状态。

如果其他文档仍写 `91 passed`、`93 passed`、`95 passed` 或 `97 passed`，那是 historical/stale 旧状态。当前以本 handoff 的 `101 passed, 2 warnings` 为准，除非你重新运行测试得到不同结果。

## 3. C - Constraints 硬边界

### 绝对不要做

- 不读取、打印、提交 `.env`。
- 不打印 Bright Data API key、proxy password、完整 proxy username。
- 不把 dirty / blocked / timeout / geo-mismatched 样本写成 clean。
- 不声称 legal discrimination、违法、lawsuit-ready、platform-wide conclusion。
- 不在提交前做大范围架构重构。
- 不把 `artifacts/`、`examples/`、raw evidence 当作可随意改写的数据。
- 不把 live Booking smoke 描述成 clean Booking evidence。
- 不默认扫描 `F:\booking`，除非用户明确要求；先读 `docs\BOOKING_SOURCE_CAPABILITY_AUDIT.md`。

### 默认不要读

- `.env`
- `artifacts/`
- `docs/archive/`
- `demo/archive/`
- 旧 PDF / old preview
- `F:\booking` 全仓库

### 可以安全说

- bounded transparency evidence
- screenshot-backed public-web audit
- country-targeted evidence package
- replayable audit artifact
- Booking market transparency evidence
- price / fee / promotion / inventory / condition lenses

### 不要说

- proves discrimination
- legal violation
- lawsuit-ready proof
- guaranteed real-time access
- guaranteed bypass
- all hotels / all countries
- platform-wide conclusion

## 4. P - Plan + Proof 下一步和验证

### 默认下一步

1. 准备或执行录屏：
  - 打开 `demo/index.html`
  - 运行 `python scripts\replay_demo.py`
  - 展示 `docs\TECHNICAL_GAPS.md` 中 live smoke receipt
  - 展示 deck / cover / submission copy
2. 用户确认后发布 public GitHub repo。
3. 托管 `demo/index.html`。
4. 上传 cover、PPTX、video、submission copy。
5. 有余力再迁移 inventory / availability demo command。

### 每次重要修改后运行

```powershell
python -m compileall -q src scripts tools
python -m pytest -q
python scripts\check_brightdata_env.py
python scripts\check_ai_review_env.py
python scripts\replay_demo.py
```

### Secret scan

```powershell
rg -n "6eb2cff8|SCREENSHOT_AI_API_KEY=.+\S|BRIGHTDATA_API_KEY=.+\S|ANTHROPIC_API_KEY=.+\S|OPENAI_API_KEY=.+\S|VISION_API_KEY=.+\S" README.md AGENTS.md docs demo scripts src tests .env.example -S
git status --short --ignored .env
```

允许命中占位符，例如：

- `BRIGHTDATA_API_KEY=...`
- `BRIGHTDATA_API_KEY=<secret>`

不允许命中真实 key 片段或非空真实 secret。

## 5. 最小读取顺序

新 agent 进入后，默认只读：

1. `docs\SACP_HANDOFF_PROTOCOL.md`
2. `AGENTS.md`
3. `docs\AI_START_HERE.md`
4. `docs\TASK_BOARD.md`
5. `docs\SUBMISSION_ASSETS.md`
6. `docs\TECHNICAL_GAPS.md`
7. 按任务需要读 `docs\BOOKING_SOURCE_CAPABILITY_AUDIT.md`

只有在具体实现或调试时才读代码。

## 6. SACP 工作循环

每轮任务按这个循环：

```text
1. State check
   读最小入口，确认当前状态是否过期。

2. Authority check
   最新用户命令 > 当前 handoff > AGENTS > AI_START_HERE。

3. Constraint check
   先确认是否会碰 secret、raw artifacts、发布、外部平台、法律声明。

4. Plan
   用最小可验证改动完成任务。

5. Proof
   跑相关命令，记录结果。

6. Receipt
   修改文档或 final answer 时写清：改了什么、验证了什么、剩什么。
```

## 7. Stop Rules

遇到以下情况先停下来问用户或做小探针：

- 需要发布 public repo、部署、上传视频、花钱或改外部账号。
- 需要真实 screenshot AI / OpenAI / Anthropic API key。
- live Booking capture 失败但用户要求“做成成功”。
- 需要读取 `.env` 或展示账号页面。
- 需要删除 raw artifacts 或重写 evidence。
- 任务要求转成完整实时监控 SaaS。
- 任务要求法律结论或平台级结论。

## 8. 反思：为什么这样写

这个协议有用，因为本项目的风险不是“找不到代码”，而是：

- 新 agent 重复大规模扫描，浪费时间并引入旧文档干扰。
- 把 `F:\booking` 的源系统能力误判成还没实现。
- 把 live smoke 的 dirty Booking timeout 误写成 clean evidence。
- 把 Bright Data key 或截图 AI key 写进文档、demo、日志。
- 为了黑客松临时加大功能，稀释主线。

SACP 把状态、权威、边界、验证拆开，能降低这些误判。Receipt Chain 让下一轮只需要读紧凑收据，而不是完整聊天记录。

## 9. 新窗口启动 Prompt

复制下面这段给新 Codex：

```text
你现在接手 F:\shadowbuyer-hackathon。先不要大规模扫描仓库。

请按 ShadowBuyer SACP handoff 协议工作：
1. 先读 F:\shadowbuyer-hackathon\docs\SACP_HANDOFF_PROTOCOL.md
2. 再读 F:\shadowbuyer-hackathon\AGENTS.md
3. 再读 F:\shadowbuyer-hackathon\docs\AI_START_HERE.md
4. 再读 F:\shadowbuyer-hackathon\docs\TASK_BOARD.md
5. 只有任务需要时再读 docs\BOOKING_SOURCE_CAPABILITY_AUDIT.md 和代码。

当前关键事实：
- 项目是 Bright Data-powered Booking market transparency evidence agent。
- 不做泛爬虫，不转完整实时监控 SaaS。
- replay 已能展示 20/20 clean captures、多维 Booking signal lenses、condition gate。
- 最新验证是 101 passed, 2 warnings。
- Bright Data live smoke 的 US geo preflight passed，但 Booking capture 是 dirty/unverified timeout，不能说成 clean Booking evidence。
- 四国 live probe `audit-20260526T095232Z` 已完成：US/SG/GB/DE 每国 1 个样本，geo preflight 4/4 passed，clean evidence 4/4，HTML/screenshot/price integrity hash 4/4；这是 single-sample live expansion proof/probe，不是统计结论（repeated_sampling_used=false，primary_p_value=null）。
- live 命令优先使用 repo-local wrapper：`python scripts\run_live_audit.py ...`，避免裸 `python -m shadowbuyer.main` 串到 F:\booking。
- 截图 AI reviewer 已预留 SCREENSHOT_AI_* 配置，默认 disabled；需要 API 时向用户要，不要写死。
- .env 已配置且被 ignore，禁止读取/打印/提交任何 secret。

默认验证命令：
python -m compileall -q src scripts tools
python -m pytest -q
python scripts\check_brightdata_env.py
python scripts\check_ai_review_env.py
python scripts\replay_demo.py

当前优先级：
1. 录制/提交包装：demo/index.html、deck、cover、VIDEO_SCRIPT、SUBMISSION_ASSETS。
2. 用户确认后发布 public repo 和 hosted demo。
3. 可选补强：把 F:\booking\tools\choice_inventory_audit.py 的库存/房态能力迁移成黑客松 repo 的一键 demo command。

硬规则：
- 不伪造 clean evidence。
- 不把 dirty/timeout/blocked sample 改成成功。
- 不声称法律歧视或平台级结论。
- 不提交 .env。
- 不默认扫描 artifacts、archive 或 F:\booking。

请先用中文简短汇报你读到的当前状态，再根据我的下一条任务执行。
```
