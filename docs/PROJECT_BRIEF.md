# ShadowBuyer Project Brief

## One Sentence

ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent that turns live hotel offer
pages into screenshot-backed, tamper-evident evidence packages for hotel revenue
teams and regulatory transparency reviewers.

## Problem

Hotels, regulators, and policy teams cannot rely on a single screenshot or a
spreadsheet scrape when public commerce pages vary by country, fees, taxes,
currency, availability, and JavaScript-rendered state.

Typical web agents can fetch data, but they usually cannot prove:

- which country exit saw the offer
- what the rendered user-facing page showed
- whether the same offer block was compared
- whether failed samples were kept
- whether price extraction stayed tied to raw evidence
- whether conclusions were statistically supported

## Solution

ShadowBuyer runs controlled web audits:

1. Coordinator defines the experiment, countries, timing window, fingerprint,
   and target offer.
2. Bright Data-backed workers fetch public pages through country-targeted
   routing.
3. Renderer captures the final visual state as screenshot evidence.
4. Storage writes raw HTML, screenshots, crops, JSON sidecars, manifests, and
   SHA-256 hashes.
5. Extraction reviewer finds the target offer block and extracts price, tax,
   fee, room, condition, and provenance fields.
6. Audit reviewer aggregates repeated samples and reports bounded findings
   without legal overclaims.

## Primary Users

### Hotel Revenue / Distribution Teams

They want to know whether OTA pages display their same offer differently across
regions, taxes, fees, currencies, and conditions.

Buying reason:

- rate-parity monitoring
- OTA display QA
- fee-transparency audits
- partner escalation evidence
- market-specific revenue diagnostics

### Regulators / Policy / Consumer Protection Teams

They want defensible evidence of public fee-transparency patterns without
claiming legal conclusions from weak samples.

Buying or adoption reason:

- consumer-facing transparency audits
- drip-pricing monitoring
- cross-country disclosure comparisons
- repeatable methodology for public reports

## Hackathon Track Fit

### Track 1: UNLOCKED - AGENT

ShadowBuyer is a multi-agent web workflow: Coordinator, Workers, Extraction
Reviewer, Audit Reviewer.

### Track 2: UNLOCKED - INTELLIGENCE

Each run becomes structured, AI-ready evidence: manifests, JSON reports,
statistical summaries, target-block extractions, and graph-lineage hooks.

### Track 3: UNLOCKED - INFRASTRUCTURE

The system addresses resilient web data infrastructure: Bright Data routing,
geo preflight, retry metadata, screenshot validation, SHA-256 hashes, append-only logs,
and replay packages.

## Current Proof

Included offline replay:

```bash
python scripts/replay_demo.py
```

Current replay result:

- experiment: `grand-luxe-same-offer-x10-20260427T101610Z`
- countries: SG, US
- captures: `20/20` clean
- target-block visual crops: `20`
- observations: `20`
- repeated sampling: true
- fingerprint controlled: true
- primary p-value: `1.593791168806624e-05`
- condition gate: blocked on taxes/fees inclusion/exclusion

## Claim Boundary

ShadowBuyer reports bounded consumer-facing transparency signals.

It does not claim:

- legal discrimination
- illegality
- broad platform conclusion from one run
- clean evidence from dirty / timeout / blocked / geo-mismatched samples
- base-rate difference when tax/fee evidence is incomplete

This boundary is a feature, not a weakness. It makes the evidence credible.

## D-Day Goal

Bright Data API access is now available. The current goal is:

1. load credentials into the hackathon repo without committing secrets
2. run secret-safe credential check
3. run tests and replay
4. run US-only live smoke
5. show at least one Bright Data-backed preflight/capture path
6. build a judge-facing demo page
7. keep replay as fallback for recording and judging
