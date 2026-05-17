# Professor / Policy Methodology Brief

## 中文使用说明

适合发给：

- public policy / MPP 教授
- consumer behavior / marketing 教授
- platform governance / industrial organization / e-commerce economics 研究者
- hospitality revenue management 研究者
- consumer law / policy 研究者

怎么发：

- 这份不是销售报价，不附价格。
- 目标是请对方指出方法论攻击点、claim boundary 和潜在 policy relevance。
- 不使用学校身份，不说“请背书商业产品”。

什么时候发：

- 向教授或政策研究者请求 20-30 分钟反馈前。
- 对方愿意看 2 页方法论 brief 时。
- AI-04 做 claim boundary review 前也可用。

不要说：

- 不说法律歧视。
- 不把教授反馈当商业 endorsement。
- 不发送原始证据或敏感执行细节。

## English Sendable Version

# Can automated audit evidence measure cross-border price-transparency asymmetry?

## Short methodology brief for feedback

ShadowBuyer is an automated audit system for studying how travel platforms present the same hotel offer to users in different countries.

The current research framing is not legal discrimination. The narrower question is:

> Can a controlled, screenshot-anchored audit measure cross-border differences in price disclosure, mandatory fee presentation, and booking-condition visibility?

## Evidence design

For each sample, the system is designed to preserve:

- rendered screenshot as the final visual anchor
- target-room or target-offer crop for focused review
- source page capture for machine-readable support
- sent request profile and timing metadata
- SHA-256 hashes and manifest references
- repeated samples within a bounded window
- market/country metadata and sample status

The demo package does not include raw evidence artifacts or sensitive operational details. Those are handled separately under research or client terms.

## Why repeated sampling matters

A single screenshot can show what happened once, but it is weak evidence for a broader claim.

The audit design therefore uses repeated observations across markets in a bounded time window. The reviewer layer should aggregate by country and report whether the evidence supports a consumer-facing transparency difference in that tested window.

## What the system compares

The audit focuses on evidence-bearing page regions:

- displayed price
- gross-estimate price where visible evidence supports it
- taxes and fees included/excluded/delayed
- cancellation terms
- breakfast or condition visibility
- promotion framing
- availability or mismatch notes

If a value is not supported by visible or captured evidence, it should remain `null` rather than inferred.

## Statistical and methodological posture

The statistical layer should support both parametric and non-parametric paths:

- normality checks where sample counts permit
- Welch's t-test for two-market parametric comparisons
- Mann-Whitney U for two-market non-parametric comparisons
- ANOVA for three or more markets where assumptions are defensible
- Kruskal-Wallis H when non-parametric inference is more appropriate

If assumptions are weak, non-parametric interpretation should be primary.

## Claim boundaries

Safe claims:

- In the tested window, the system observed a consumer-facing transparency difference across specified country views.
- The evidence is screenshot-anchored and sample-level artifacts are hash-referenced.
- Additional markets, properties, platforms, and time windows would be needed for broader claims.

Unsafe claims:

- The platform violated law.
- The platform discriminates across the whole service.
- The audit proves a specific revenue loss.
- One observation is sufficient for policy or legal conclusions.

## Feedback requested

I am looking for methodological feedback on:

1. Is cross-border fee and price-disclosure asymmetry a meaningful policy question?
2. Where would this evidence design be attacked?
3. What minimum sampling design would be credible for a policy memo?
4. Which claim boundaries should be explicit before public-interest use?
5. Which research or policy communities would find this evidence useful?

