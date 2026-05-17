# AI Startup / Accelerator AgentOps Demo

## 中文使用说明

适合发给：

- AI startup founder
- accelerator program lead
- 正在用 AI coding agents 的工程团队
- 企业 AI innovation / AI governance 团队
- 产品经理、工程经理、CTO office

怎么发：

- 这是第二产品线，不要抢 OTA 审计主线。
- 发给 AI 圈时主打“真实复杂项目里的多 AI 员工协作、工作留痕和决策链”。
- 不发原始聊天记录、代码库、反爬细节、敏感失败日志。

什么时候发：

- 对方是 AI team / accelerator，不是酒店客户。
- 对方问 ShadowBuyer 是怎么用 AI agents 运转的。
- 有 workshop 或 founder session 机会时。

不要说：

- 不说这是绕过平台教程。
- 不卖原始日志 dump。
- 不包含学校、人脉、客户或敏感系统信息。

## English Sendable Version

# AgentOps case study

## How a one-person AI company manages multi-agent engineering work

ShadowBuyer began as a complex audit system, but the operating system behind the project has become a second product opportunity:

> A real case study of how a human founder coordinates multiple AI agents for engineering, sales, policy, evidence review, debugging, decision-making, and worklog discipline.

## What teams can learn

The case study is designed for teams adopting AI coding agents and AI-assisted product work:

- how to assign AI workers clear roles
- how to keep engineering, sales, and policy work separated
- how to make AI work auditable through worklogs
- how to preserve decision traces instead of losing context in chat
- how to prevent agents from overstating conclusions
- how to use human review when AI output affects evidence or customer claims

## What the demo includes

The first case-study pack can include:

- one-page executive summary
- AI employee operating model
- role map for engineering, sales, policy, and PMO agents
- worklog template
- decision trace template
- selected sanitized failure-to-decision examples
- workshop outline for founder or engineering teams

## Sanitized decision trace sample

```json
{
  "case_id": "SB-ADR-DEMO-001",
  "domain": "evidence_workflow",
  "failure_mode": "A generated summary overstated what the captured evidence supported.",
  "human_observation": "The conclusion needed a narrower claim boundary.",
  "ai_initial_hypothesis": "The report could present the pattern as a broad platform behavior.",
  "adversarial_challenge": "One bounded audit window cannot support a platform-wide claim.",
  "decision": "Report only the tested target, markets, and window.",
  "rejected_options": ["Use platform-wide language", "Hide sample limitations"],
  "verification": "Claim-boundary note added to the deliverable.",
  "final_lesson": "Evidence systems need explicit output limits, not just better extraction."
}
```

## Workshop option

A 2-hour workshop can cover:

- designing an AI employee operating system
- dividing agent responsibilities
- creating worklog and decision-trace discipline
- reviewing AI output for overclaim risk
- turning complex project history into reusable organizational knowledge

## Boundary

This is not a release of raw chats, credentials, private code, customer information, or platform-specific operational details.

It is an AI engineering and governance case study, not a tutorial for platform evasion or unsafe automation.

Suggested next step:

> If this is relevant to your founders or engineering teams, I can share a short case-study outline and propose a 60-120 minute founder workshop.

