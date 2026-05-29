# ShadowBuyer 代码库 Review 与中文命名规范

最后更新：2026-05-26

本文记录一次轻量代码库 review，并给出中文命名规范。目标不是大改代码，而是让黑客松提交、AI 接力、录屏讲解和后续实现使用同一套词。

## Review 结论

### 需要优先修复

1. `README.md` 的当前状态已经过期。
   - 现象：仍写 `up to three country-targeted workers`、`91 tests passing`。
   - 当前事实：本地验证已到 `95 passed, 2 warnings`，并且黑客松 country probe 已支持最多 4 workers。
   - 风险：评委或新 agent 会误以为项目仍停留在旧并发和旧测试基线。

2. 裸跑 `python -m shadowbuyer.main` 可能导入错误仓库。
   - 现象：当前机器上裸命令导入到 `F:\booking\src\shadowbuyer`，不是 `F:\shadowbuyer-hackathon\src\shadowbuyer`。
   - 风险：live smoke / multi-country audit 可能运行旧代码，尤其会重新触发旧的 `max_workers <= 3` 限制。
   - 建议：文档命令统一使用显式本仓库路径，例如 PowerShell：
     ```powershell
     $env:PYTHONPATH='F:\shadowbuyer-hackathon\src'
     python -m shadowbuyer.main --countries US,SG,GB,DE --repetitions 1 --max-workers 4 --disable-neo4j
     ```
   - 也可以新增一个 repo-local wrapper script，避免每次手写 `PYTHONPATH`。

3. AI 入口状态需要同步。
   - 现象：`AGENTS.md`、`docs/AI_START_HERE.md`、`docs/TASK_BOARD.md` 仍以 `93 passed` 和旧 US-only smoke 为主。
   - 当前事实：已有四国 single-sample live expansion probe：`US,SG,GB,DE`，`4/4` geo preflight passed，`4/4` clean evidence captures，HTML + screenshot + SHA-256/price integrity hashes 均 OK。
   - 约束：必须标明这是 single-sample probe，不是统计结论。

### 当前可信状态表达

可以说：

- `SG/US replay` 是主证据：`20/20 clean`，重复采样，condition gate 有结果。
- `US/SG/GB/DE single-sample live expansion probe` 已打通：每国 1 次，`4/4 clean evidence`，HTML + screenshot + SHA-256 链路完整。
- 四国 probe 是能力展示和 Bright Data live proof，不是多国统计显著结论。

不要说：

- 四国已经证明平台级差异。
- 四国样本有统计显著性。
- dirty / timeout / blocked / geo-mismatched sample 是 clean evidence。
- 法律歧视、违法或诉讼级 proof。

## 命名总原则

1. 名字先表达证据状态，再表达业务含义。
   - 好：`clean_evidence_count`
   - 差：`success_count`，因为 success 容易掩盖截图、geo 与 SHA-256 是否完整。

2. 用 `capture / extraction / report / manifest` 表示证据链阶段。
   - `capture`：抓取与渲染后的原始证据。
   - `extraction`：从证据里抽出的结构化观察。
   - `manifest`：证据目录和哈希账本。
   - `report`：对外可读的审计结论与边界。

3. 用 `country / geo_target / audit_group` 区分三种层级。
   - `country`：国家码，如 `US`、`SG`、`GB`、`DE`。
   - `geo_target`：Coordinator 发出的具体路由目标，可含 ZIP、city、region。
   - `audit_group_key`：统计分组键；一国多地区审计时不能只用 country。

4. 用 `dirty / unverified / timeout / blocked` 明确失败类型，不合并成 `failed` 后丢失语义。

5. 用 `claim_boundary` 命名对外边界，避免把研究观察写成法律结论。

## 核心术语中文解释

| 英文名 | 中文建议 | 含义 |
| --- | --- | --- |
| `ShadowBuyer` | 影子买家 / ShadowBuyer | 模拟不同国家用户视角的证据 agent。对外保留英文品牌名。 |
| `Coordinator` | 协调器 | 生成实验计划、统一 fingerprint、分发任务。Worker 不能自己发明实验条件。 |
| `Worker` | 采集工人 / 采集节点 | 按 Coordinator 给定上下文访问页面、保存 HTML 与截图。 |
| `ExtractionReviewer` | 抽取审查器 | 从已保存证据中抽取价格、税费、促销、条件等字段。 |
| `AuditReviewer` | 审计审查器 | 聚合样本、跑统计、输出带 claim boundary 的 report。 |
| `RawCapture` | 原始采集结果 | Worker 内存输出，HTML bytes 还未最终落盘成 manifest 记录。 |
| `CaptureResult` | 持久化采集证据 | 已落盘、带 HTML + screenshot path 和 SHA-256 的证据记录。 |
| `ExtractionResult` | 抽取观察 | 从某个 capture 中抽出的结构化字段。null 表示证据不支持，不是失败。 |
| `EvidenceManifest` | 证据清单 | 每个 artifact 的路径、状态和哈希账本。 |
| `DisparityReport` | 差异审计报告 | 报告 consumer-facing 差异，不报告法律结论。 |
| `clean_evidence` | 干净证据 | HTML + screenshot + SHA-256、geo 与状态均满足审计门槛。success 不能直接等同于 clean evidence。 |
| `dirty evidence` | 脏证据 | dirty / timeout / blocked / geo-mismatched sample、截图缺失或哈希不匹配等不可当 clean 的样本。 |
| `geo_preflight` | 地理预检 | 在 Booking capture 前确认 Bright Data 出口国家是否符合目标国家。 |
| `target_block` | 目标 offer 区块 | 同一房型/同一报价 DOM 区块，用于避免拿不同商品比较。 |
| `condition_gate` | 条件等价门 | 检查税费、取消、早餐、促销等条件是否可比。 |
| `price_integrity_hash` | 价格完整性哈希 | 将抽取价格字段与 HTML、截图、offer block 等证据绑定。 |
| `claim_boundary` | 结论边界 | 明确本系统只报告可见透明度证据，不越界到法律定性。 |

## 推荐命名模式

### Python 文件

- `snake_case.py`
- 动词脚本用 `run_`、`check_`、`make_`、`build_` 开头。
- 审计工具用领域名结尾，例如 `choice_inventory_audit.py`、`evidence_auditor.py`。

### Python 类

- Pydantic 合同用名词：`ExperimentConfig`、`RawCapture`、`ExtractionResult`。
- Agent 类用角色名：`Coordinator`、`BookingWorker`、`AuditReviewer`。
- 不建议用 `Manager` 泛称，除非确实管理生命周期或持久化边界，例如 `EvidenceManager`。

### 字段

- 布尔值用状态语义：`fingerprint_controlled`、`jitter_disclosed`、`clean_evidence`。
- 哈希字段必须带算法：`html_sha256`、`screenshot_sha256`、`offer_block_sha256`。
- 路径字段必须带 `_path`：`screenshot_path`、`evidence_manifest_path`。
- 估算值必须带 `estimate`：`gross_price_usd_estimate`、`base_price_raw_estimate`。
- 原币值用 `raw`，标准化美元用 `usd`：`raw_price`、`normalized_usd_price`。

### 命令与脚本

推荐：

```powershell
$env:PYTHONPATH='F:\shadowbuyer-hackathon\src'
python -m shadowbuyer.main --countries US,SG,GB,DE --repetitions 1 --max-workers 4 --disable-neo4j
```

不推荐在本机直接写：

```powershell
python -m shadowbuyer.main ...
```

原因：机器上可能同时存在 `F:\booking` 和 `F:\shadowbuyer-hackathon`，裸导入会串仓库。

## 对外叙事命名

推荐英文：

> ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent.

推荐中文：

> ShadowBuyer 是 Bright Data 驱动的 Booking 市场透明度证据 agent。

四国 probe 推荐说法：

> We ran a four-country single-sample live expansion probe across US, SG, GB, and DE. It produced clean HTML + screenshot + SHA-256 evidence for all four exits, with a claim boundary. This is live capability evidence, not a statistical conclusion.

中文：

> 我们跑通了 US、SG、GB、DE 四国 single-sample live expansion probe，四国都拿到了 HTML + screenshot + SHA-256 clean evidence。但这是 live 能力证据，不是统计显著结论。

## 禁止命名与禁止表达

不要使用：

- `proof_of_discrimination`
- `legal_violation`
- `lawsuit_ready`
- `bypass_guaranteed`
- `all_countries_supported`
- `platform_wide_result`

建议替代：

- `transparency_asymmetry`
- `consumer_facing_disparity`
- `fee_transparency_signal`
- `country_targeted_evidence`
- `bounded_audit_report`
- `single_sample_probe`

## 下一步建议

1. 更新 `README.md`：把 `up to three workers` 改成默认 3、probe 可 4；把 `91 tests passing` 改成当前验证结果。
2. 更新 AI 入口文档：加入四国 probe receipt，但明确 single-sample boundary。
3. 增加 repo-local live 命令 wrapper，避免 `python -m shadowbuyer.main` 串到 `F:\booking`。
4. 录屏时主线仍用 `SG/US 20/20 replay`，四国 probe 作为 Bright Data live expansion proof。
