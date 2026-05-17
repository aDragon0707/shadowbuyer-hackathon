---
type: external_demo
status: active
owner: AI-01
updated: 2026-05-14
audience: external referral / hotel commercial team / OTA consultant
claim_boundary: commercial demo only; screenshot-backed OTA display audit, not legal conclusion
---

# ShadowBuyer 外部分发演示稿

## 一句话

ShadowBuyer 审计的是 OTA 展示，而不是酒店库存本身。

我们想知道：同一家酒店、同一个房型、同一组入住条件，在 Booking.com 上给新加坡、美国、英国用户看到的价格、税费和预订条件是否一样。

这不是比价工具，也不是法律结论。它是一套面向酒店、收益管理团队和顾问的 OTA 展示证据包：用受控国家视角、截图、HTML、目标房型截取、hash、manifest、报告和重复采样，把“客人到底看到了什么”变成可复核材料。

## 最短演示脚本

**开场：**

ShadowBuyer 审计的是 OTA 展示，而不是酒店库存本身。我们想知道，同一家酒店、同一个房型，在 Booking.com 上给新加坡、美国、英国用户看到的价格、税费和条件是否一样。

**案例：**

Capella Singapore 的诊断样本用 SG / US / GB 三个国家视角采集同一个 Booking.com villa offer。三个样本都是 clean evidence，保留了 HTML、截图、目标房型截图和 hash。

**能力：**

系统可以做 geo preflight、受控 fingerprint、重复采样、target room block extraction、price-integrity hash、manifest、报告和非参数统计。Grand Luxe 案例已经跑过 `SG/US/GB x10`，`30/30` clean。

**收束：**

第一轮商业化不卖 SaaS，也不卖法律结论。我们卖一个 7-10 天的 audit sprint，帮酒店或顾问拿到一套可复核的 OTA 展示证据包。

## 为什么这件事值得看

酒店通常知道自己的官网价格，但不一定知道 OTA 在不同国家视角下如何包装同一个 offer。

ShadowBuyer 可以帮助管理层看到：

- displayed price 是否因国家视角不同而变化
- gross estimate 与 displayed price 是否指向不同结论
- 税费是 included、excluded，还是延后展示
- 同一个目标房型的取消、早餐、付款、促销文案是否一致
- 这些差异是一次偶然信号，还是 bounded window 内可重复观察到的展示差异

对酒店来说，真正的问题不是先判断“谁对谁错”，而是先拿到一套可复核证据：OTA 到底如何向不同国家的客人展示你的产品。

## Capella Singapore 诊断案例

ShadowBuyer 已经对 Booking.com 上的 Capella Singapore 做过一次 `SG/US/GB x1` 诊断采集。

| 字段 | 状态 |
|---|---|
| OTA | Booking.com |
| 酒店 | Capella Singapore |
| 目标房型 | One-Bedroom Villa with Private Pool |
| 国家视角 | SG / US / GB |
| clean captures | `3/3` |
| 保留证据 | HTML、full screenshot、target room crop、hash |

诊断观察：

| 国家视角 | 展示价格 | USD 标准化 | Gross estimate | 税费展示 |
|---|---:|---:|---:|---|
| SG | `S$ 4,352.04` | `USD 3,220.51` | `USD 3,220.51` | includes taxes and charges |
| US | `$2,907` | `USD 2,907.00` | `USD 3,168.63` | visible included / excluded fee structure |
| GB | `£2,337` | `USD 3,213.61` | `USD 3,213.61` | includes taxes and charges |

这个案例说明：系统可以锁定同一个 Booking.com villa offer，用不同国家视角采集，并把价格、税费展示、目标房型截图和 hash 绑定到同一套证据链里。

它是 `x1` 诊断样本，用来展示初始信号和系统能力；更强的结论需要重复采样和更完整的方法审查。

## 优质 OTA 数据资源能力

ShadowBuyer 不是只能拿“短平快”的页面价格。它真正有价值的地方，是能把 Booking.com 上原本分散、动态、难复核的展示信息，转成高质量、结构化、可复核的数据资源。

理论上，只要 Booking.com 页面能在目标条件下向用户展示，ShadowBuyer 就可以把它纳入审计范围，并按证据链标准采集。

当前能力边界包括：

- 指定 Booking.com 酒店 URL、入住日期、退房日期、人数、房间数
- 指定国家视角，例如 SG / US / GB
- 指定目标房型或 rate block，避免把不同产品混在一起比较
- 采集原始 HTML、最终渲染截图、目标房型截图
- 抽取 price、currency、displayed lens、gross lens、base lens
- 抽取 taxes、fees、cancellation、breakfast、promotion、payment condition 等展示条件
- 保留 geo preflight、headers、timing、attempt/retry metadata
- 生成 price-integrity hash、manifest、报告和统计摘要
- 对重复样本做非参数统计，例如 Mann-Whitney / Kruskal-Wallis

这意味着我们能交付的不只是“某一刻的价格截图”，而是更有商业价值的数据资源：

- 同一酒店在不同国家视角下的 OTA 展示结构
- 同一房型在不同市场中的价格、税费、取消、早餐、付款条件差异
- displayed / gross / base 三个价格镜头的可复核记录
- 多次采样后的稳定差异、偶发差异和 dirty sample 记录
- 可被酒店管理层、收益管理顾问、政策研究者继续复盘的数据底稿
- 可扩展到更多酒店、更多日期窗口、更多国家视角、更多 OTA 展示字段的数据资产

能力边界也很清楚：

- 页面没有展示、字段不可见、证据不足时，输出 `null`，不猜
- 官网截图不能直接等同于 audit-grade evidence，除非后续也补齐 HTML + screenshot + hash 采集
- base-rate 不同不能在证据字段为 null 时强行下结论
- 单次诊断样本只能说明初始信号和系统能力，不能说明统计显著

## 已跑通的强样例：Grand Luxe x10

为了证明系统不只会做一次性截图对比，ShadowBuyer 已经跑通过 Grand Luxe target offer 的 `SG/US/GB x10` 控制采样。

| 字段 | 结果 |
|---|---|
| 国家视角 | SG / US / GB |
| 样本 | `30/30` clean |
| target offer block | `30/30` matched |
| full screenshots | `30/30` verified |
| target-block crops | `30/30` verified |
| price-integrity hashes | `30/30` verified |
| 统计路径 | Mann-Whitney pairwise tests |

这说明 ShadowBuyer 具备重复采样、同房型锁定、跨国家视角、视觉证据校验、统计审查和报告输出的组合能力。

## 核心竞争力

**1. 不是爬价格，是证据链**

普通抓取只给一个数字。ShadowBuyer 把数字绑定回国家视角、HTML、截图、目标房型截图、hash、manifest 和报告。

**2. Screenshot-backed evidence**

OTA 争议最终关心的是客人看到了什么。ShadowBuyer 把最终渲染截图作为视觉锚点，HTML 是机器抽取和复核支持。

**3. 锁定同一个 offer**

系统支持 target room block extraction。匹配失败时保持 `null`，不把页面上的其他价格误当成同一产品。

**4. 多价格镜头**

displayed、gross、base 分开报告。证据不足时不强行合并成一个“看起来漂亮”的结论。

**5. 可重复采样**

系统支持 bounded-window repeated sampling，帮助区分一次性偶然信号和可重复观察到的展示差异。

**6. 边界清楚，商业上更容易推进**

我们聚焦 transparency asymmetry、fee transparency asymmetry、bounded-window finding，把结论限定在证据能够支持的范围内。

## 第一轮商业化产品

**OTA Transparency Audit Sprint**

第一轮不卖 SaaS，不卖长期平台，也不卖法律结论。先卖 7-10 天的审计冲刺服务。

典型交付：

- 1 个 OTA
- 1-3 个目标酒店 / 房型 / 日期组合
- 3 个国家视角
- 每个市场可做重复采样
- 截图支持的 evidence package
- 管理层摘要
- 方法边界说明
- 可复核 evidence index

适合用来做：

- 酒店内部 OTA 展示透明度审计
- 收益管理和分销团队的渠道复盘
- 顾问项目中的独立证据包
- direct booking / OTA parity 讨论前的事实底稿
- 政策或平台治理研究的早期样本

## 联系方式

如果你对酒店 OTA 展示审计、Booking.com country-view diagnostic、或第一轮 audit sprint 感兴趣，可以联系：

邮箱：contact@example.com

微信：available upon request
