# Booking 源系统能力对照审计

最后更新：2026-05-26

本文给后续 AI 和黑客松执行者看的结论：`F:\booking` 不是简单的 OTA 价格审计原型。它已经具备多维 Booking 市场透明度审计能力。`F:\shadowbuyer-hackathon` 当前任务不是推翻原系统，而是把这些能力收束成 Bright Data 黑客松最容易理解、最容易录制、最能体现品牌价值的提交包。

## 结论

ShadowBuyer 的正确打法应升级为：

> Bright Data-powered Booking market transparency evidence agent.

黑客松演示主线仍然以“价格 + 税费 + 费用展示”为第一证据线，因为它最贴合 Bright Data travel / pricing / fee-transparency use case，也最容易在 2-3 分钟内讲清楚。

但对外叙事不能再把房态、促销、会员价、取消政策、早餐、付款条件说成遥远 roadmap。它们在源系统里已有实现或专门工具支撑，应该表达为：

- 已有证据模型覆盖多维 offer signals。
- 当前 demo 聚焦 price / fee transparency 作为最强 wedge。
- 后续 live run 可以打开 inventory、promotion、condition lenses。

2026-05-26 同步状态：

- 已接入黑客松 repo 的代码层：价格/税费/费用展示、gross/base/displayed lenses、促销、取消、早餐、payment/prepayment 文本、same-offer block、DOM subtree hash、HTML+screenshot、target crop、price integrity hash、dirty sample discipline。
- 已接入黑客松 replay 展示层：displayed/gross/base price lens、tax_fee_statuses、cancellation_policy、breakfast_included、promotion_label、price_basis、condition gate。
- 已预留但默认关闭：截图 AI reviewer 配置位 `SCREENSHOT_AI_*` 与 `scripts/check_ai_review_env.py`。
- 尚未迁成黑客松一键命令：`F:\booking\tools\choice_inventory_audit.py` 的 inventory/availability 深度审计。
- 当前 live Booking smoke 仍是 dirty/unverified timeout；不要把它写成 clean live Booking evidence。

## 已实现能力矩阵

| 能力 | 源系统状态 | 证据位置 | 黑客松表达 |
| --- | --- | --- | --- |
| 价格、税费、费用展示 | 已实现 | `F:\booking\src\shadowbuyer\models\extraction.py`, `F:\booking\src\shadowbuyer\agents\extraction_reviewer.py`, `F:\booking\tests\test_target_offer_block.py` | 主演示线：dynamic pricing、rate parity、fee transparency |
| gross / base / displayed price lenses | 已实现 | `F:\booking\src\shadowbuyer\agents\audit_reviewer.py`, `F:\booking\tests\test_target_offer_block.py` | 证明不是只抓一个价格 token，而是理解税费口径 |
| 房态、库存、可订性 | 已有专门审计工具 | `F:\booking\tools\choice_inventory_audit.py` | 作为 travel intelligence lens，不抢主线但要明确已可分析 |
| 促销、折扣、Genius / member deal | 已实现 | `F:\booking\src\shadowbuyer\models\extraction.py`, `F:\booking\src\shadowbuyer\agents\extraction_reviewer.py`, `F:\booking\tests\test_target_offer_block.py` | 个性化展示、地区差异、动态 offer 审计 |
| 取消政策、早餐、付款/预付条件 | 已实现 | `F:\booking\src\shadowbuyer\models\extraction.py`, `F:\booking\src\shadowbuyer\agents\extraction_reviewer.py` | condition-equivalence gate，证明不是简单比价 |
| 同一房型/同一 offer block | 已实现 | `F:\booking\src\shadowbuyer\rag\chunker.py`, `F:\booking\tests\test_target_offer_block.py` | 解决“不是同一个商品怎么比较”的评委质疑 |
| HTML + rendered screenshot | 已实现 | `F:\booking\src\shadowbuyer\net\renderer.py`, `F:\booking\src\shadowbuyer\storage\evidence.py` | 视觉证据优先，适合监管/审计叙事 |
| target-block crop | 已实现 | `F:\booking\src\shadowbuyer\net\renderer.py`, `F:\booking\src\shadowbuyer\storage\evidence.py` | 视频中可以展示“证据不是一整页糊图” |
| SHA-256 / price integrity hash | 已实现 | `F:\booking\src\shadowbuyer\storage\evidence.py` | tamper-evident evidence chain |
| dirty sample discipline | 已实现 | `F:\booking\src\shadowbuyer\storage\evidence.py`, `F:\booking\AGENTS.md` | live smoke timeout 也不硬说成功，反而增强可信度 |

## 关键代码证据

### 1. 多维字段模型

`F:\booking\src\shadowbuyer\models\extraction.py` 已定义：

- `PriceEvidence`
- `taxes_fees_texts`
- `included_mandatory_fees_*`
- `excluded_mandatory_fees_*`
- `gross_price_*_estimate`
- `base_price_*_estimate`
- `ConditionsEvidence`
- `cancellation_policy`
- `breakfast_included`
- `promotion_label`
- `promotion_texts`
- `offer_block_sha256`
- `screenshot_path`
- `target_block_screenshot_path`

这说明源系统的数据契约已超过“价格行抓取”，是 offer-level evidence contract。

### 2. ExtractionReviewer 已抽取多维信号

`F:\booking\src\shadowbuyer\agents\extraction_reviewer.py` 已调用：

- `_extract_price`
- `_extract_price_basis`
- `_extract_taxes_included`
- `_extract_taxes_fees_texts`
- `_extract_condition_texts`
- `_extract_cancellation_policy`
- `_extract_breakfast_included`
- `_extract_promotion_texts`
- `_extract_promotion_label`

同时它会记录：

- `target_offer_block_status`
- `price_dom_hash`
- `offer_block_dom_hash`
- `target_block_visual_qa_crop_present`

### 3. AuditReviewer 已按促销和条件打标签

`F:\booking\src\shadowbuyer\agents\audit_reviewer.py` 已跟踪：

- `promotions_by_country`
- `cancellation_by_country`
- `gross_by_country`
- `base_by_country`
- `condition_equivalence`

并可输出：

- `PROMOTION_DISPARITY`
- `CONDITIONS_DISPARITY`
- `FEE_TRANSPARENCY_ASYMMETRY`
- `PRICE_DISPARITY`

### 4. 库存/房态有专门工具

`F:\booking\tools\choice_inventory_audit.py` 已解析：

- `b_rooms_available_and_soldout`
- `b_has_room_inventory`
- `target_inventory`
- `room_signature`
- `cheapest_room`
- `scarcity_messages`

这部分暂未作为黑客松主录屏线，但它是非常好的扩展论据：ShadowBuyer 可以从价格透明度进入更完整的 Booking travel intelligence。

### 5. 测试覆盖不是摆设

`F:\booking\tests\test_target_offer_block.py` 明确测试了：

- target room offer block matching
- 不回退到页面第一个价格
- total stay 优先于 per-night
- taxes included / excluded
- free cancellation
- breakfast included
- Genius deal
- condition-equivalence gate
- gross price estimate
- base price estimate
- displayed / gross arrays in report

这组测试是我们向评委说明“不是简单 scraper”的最强内部证据。

## 与黑客松项目的关系

`F:\shadowbuyer-hackathon` 当前比 `F:\booking` 更强的地方：

- Bright Data API key / zone 本地配置已接入。
- Web Unlocker REST readiness checker 已完成。
- US geo preflight 已通过。
- 评委 demo 页面、cover、deck、video script 已完成。
- 文档、提交文案、claim boundary 更适合黑客松。
- 项目入口对 AI 接力更清楚。

`F:\shadowbuyer-hackathon` 当前比 `F:\booking` 弱或待同步的地方：

- 原系统的 inventory audit 工具还没有成为黑客松 repo 的主 demo 命令。
- 当前 live Booking capture 是 dirty/unverified timeout，不能替代 replay 证据。
- deck/video 可以继续补一句：source system already covers price, fee, inventory, promotion, and conditions; demo focuses on price/fee evidence.
- 截图 AI reviewer 目前是配置预留和旧 LLM 通道，等用户确认 API/provider 后再开启，不在无 key 状态下硬依赖。

## 官方想看到什么

Bright Data 主办方最想看到的不是“又一个 Booking scraper”，而是：

1. Bright Data 是核心能力，不是 logo。
2. AI agent 能使用 live public web data。
3. 数据不是一次性 CSV，而是能产生 business intelligence。
4. 有真实动态网页难题：geo、bot、rendering、volatile DOM、失败样本。
5. 有 demo，可复现、可解释、可录屏。
6. 有商业落点：travel pricing intelligence、fee transparency、market monitoring readiness。

所以我们的策略是正确的，但表达需要更进攻：

- 第一层：price / tax / fee transparency，主线最强。
- 第二层：same-offer condition gate，证明不是粗糙比价。
- 第三层：availability / promotion / cancellation lenses，证明可扩展到 Booking 多维 travel intelligence。
- 第四层：Bright Data + evidence chain，证明我们是 agent infrastructure。

## 推荐提法

对外英文：

> ShadowBuyer is a Bright Data-powered evidence agent for Booking market transparency. It audits not only displayed prices, but also taxes, fee disclosure, offer conditions, promotions, and inventory signals, while preserving screenshot-backed artifacts and conservative claim boundaries.

对内中文：

> 我们不是只审计 OTA 价格。我们做的是 Booking 市场透明度证据 agent：价格、税费、促销、房态、取消/早餐/付款条件都能进入同一套证据链。黑客松演示先打最硬的价格与税费透明度，不转泛爬虫，也不转完整实时监控 SaaS。

## 后续任务

1. 把 `choice_inventory_audit.py` 的思想迁移成黑客松 repo 的可运行 demo 命令。
2. 录屏前决定截图 AI reviewer provider：OpenAI、Anthropic、或继续 disabled。
3. 如果启用截图 AI，把 API 放在 `.env` 的 `SCREENSHOT_AI_API_KEY`，只用 `scripts/check_ai_review_env.py` 验证，不打印密钥。
4. deck/video 补一句：source system already covers price, fee, inventory, promotion, and conditions; demo focuses on price/fee evidence.
