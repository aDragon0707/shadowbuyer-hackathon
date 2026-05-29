# ShadowBuyer 6-Slide Deck Outline

Use this as the source copy for PPTX, Google Slides, or a rendered static deck.

## Slide 1 - Live Web Data Is Not Evidence

Claim:

> AI agents can access public pages, but businesses need proof of what was seen.

Visual:

- left: fragile scraped row
- right: evidence package with screenshot + hash + report

Speaker note:

> Hotel pricing pages are dynamic, localized, and JavaScript-rendered. A single
> scrape cannot prove geography, visual state, same-offer matching, or claim
> validity.

## Slide 2 - ShadowBuyer Agent Architecture

Claim:

> ShadowBuyer turns a public page into a bounded audit through a 1-3-1 agent
> workflow.

Visual:

```text
Coordinator -> Bright Data-backed Workers -> Reviewer layer
```

Speaker note:

> The coordinator controls experiment design and fingerprint. Workers collect
> evidence. Reviewers extract, compare, and bound the conclusion.

## Slide 3 - Bright Data Access Layer

Claim:

> Bright Data makes the geographic public-web experiment credible.

Visual:

- Web Unlocker REST
- country routing
- geo preflight
- SuperProxy-ready path

Speaker note:

> Before comparing hotel offers, the system must know where the request exited.
> Geo preflight prevents contaminated samples from becoming clean evidence.

## Slide 4 - Evidence Package And Replay

Claim:

> ShadowBuyer returns replayable evidence, not just rows.

Visual:

- HTML SHA-256
- screenshot SHA-256
- target crop
- manifest
- report
- price integrity hash

Speaker note:

> Replay is a feature. It lets judges, hotel teams, or reviewers inspect the
> same captured evidence after the live web has changed.

## Slide 5 - Hotel + Regulator Business Value

Claim:

> The same evidence chain serves revenue teams and transparency reviewers.

Visual:

- Hotel revenue audit
- OTA display QA
- fee-transparency review
- policy methodology package

Speaker note:

> Hotels need partner escalation evidence. Regulators need conservative,
> reproducible public-page evidence without legal overclaims.

## Slide 6 - Demo Status And Next Step

Claim:

> The hackathon demo is ready as a live-smoke plus replayable evidence package.

Visual:

- `101 passed, 2 warnings`
- replay `20/20 clean`
- four-country single-sample live expansion probe: US/SG/GB/DE `4/4` clean, not a statistical conclusion
- monitoring-ready roadmap

Speaker note:

> We are not building a broad monitoring SaaS in five days. We are making the
> evidence agent excellent, then showing how each audit package becomes a
> future monitoring checkpoint.
