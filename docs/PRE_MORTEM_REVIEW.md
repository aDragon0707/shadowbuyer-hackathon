# ShadowBuyer Pre-Mortem Review

Last updated: 2026-05-26

Status: historical reference. For current execution, read `AGENTS.md`,
`docs/AI_START_HERE.md`, and `docs/TASK_BOARD.md`.

Purpose: review what could make the hackathon submission fail even though the
codebase looks substantial.

## Executive Judgment

ShadowBuyer has real technical substance, but the current risk is not missing
architecture. The risk is failing to convert the architecture into a short,
credible, Bright Data-proven demo.

The strongest path is:

```text
Replay evidence package -> Bright Data smoke -> judge-facing demo page ->
hotel + regulator business story -> claim boundary
```

Do not try to prove everything live.

## What Is Strong

### 1. Evidence architecture is unusually defensible

Most hackathon scrapers will show a table. ShadowBuyer can show:

- raw HTML
- rendered screenshot
- target-block crop
- SHA-256 hashes
- manifest
- report
- price integrity hash
- failed sample preservation
- condition-equivalence notes

This is the technical moat.

### 2. Three tracks can be credibly claimed

- Agent: Coordinator + Workers + Reviewers
- Intelligence: structured reports and audit-ready evidence
- Infrastructure: geo preflight, retry metadata, hashes, replay package

The project should not sound like it only belongs to Track 1.

### 3. Hotel + regulator is a strong wedge

Hotel buyer gives business value. Regulator gives social credibility and
methodology seriousness.

### 4. Replay is a feature

Replay should not be apologized for. It is the audit feature that makes the
system reproducible.

## What Is Weak

### 1. No fresh Bright Data proof in this repo yet

This is the largest weakness.

Code exists, old evidence exists, but the hackathon repo has not yet produced
a fresh Bright Data-backed run.

Consequence:

- judges may see it as repackaged research unless a fresh smoke is shown
- Bright Data sponsor may ask "where is our product in the demo?"

Fix:

- run a minimal US-only smoke after API key arrives
- show geo preflight or capture attempt
- preserve artifacts locally

### 2. Demo page is not judge-facing yet

`demo/hackathon_status.html` is useful internally, but judges need a product
page, not a worklog.

Fix:

- create `demo/index.html`
- lead with problem, product, Bright Data, evidence, business value

### 3. Submission assets are not created

Missing:

- cover image
- slides
- video
- public GitHub URL
- application URL

This is a presentation risk, not a code risk.

### 4. Too many docs can dilute action

Docs are now complete enough. More documents will not improve D-Day odds unless
they directly support submission, demo, or live proof.

Fix:

- use `START_HERE.md`
- execute `D_DAY_EXECUTION_PLAN.md`
- keep `TASK_BOARD.md` current
- do not create new planning docs unless a real new constraint appears

### 5. Existing example points to older research run

The replay data is useful, but it comes from prior work. That is acceptable if
framed honestly as stored evidence, but the final submission should include at
least one fresh Bright Data smoke attempt from this repo.

## Judge Failure Modes

### Failure Mode A - "This is just scraping"

Likely cause:

- demo shows only extracted prices
- no manifest/hashes/screenshots shown

Counter:

- show evidence chain first
- say "this returns audit packages, not rows"

### Failure Mode B - "Where is Bright Data?"

Likely cause:

- only replay demo shown
- no geo preflight or live smoke output

Counter:

- run fresh Bright Data smoke
- show `UnlockerClient`
- show country routing tests
- show preflight record

### Failure Mode C - "The claim is too strong"

Likely cause:

- saying price discrimination, legal violation, platform-wide conclusion

Counter:

- say transparency asymmetry
- say consumer-facing evidence
- say bounded run
- say not legal conclusion

### Failure Mode D - "This is too academic"

Likely cause:

- too much statistics and methodology before buyer pain

Counter:

- start with hotel revenue team
- show partner escalation evidence
- then show regulator as second use case

### Failure Mode E - "Demo breaks live"

Likely cause:

- trying multi-country live run during recording
- Booking slow/blocking

Counter:

- record with replay-first path
- use live smoke only as proof of Bright Data access
- do not attempt x10 during demo

## Optimization Plan

## P0 - Do Now

1. Load Bright Data credentials into local `.env`.
2. Run secret-safe credential check.
3. Run tests, compile check, and replay.
4. Run US-only smoke.
5. If smoke passes, capture its manifest/report path in `TECHNICAL_GAPS.md`.
6. Build `demo/index.html`.
7. Record 2-3 minute video.
8. Prepare GitHub/public URL.

## P1 - Do If P0 Is Stable

1. Add `scripts/check_brightdata_env.py`.
2. Add `scripts/demo_all.py`.
3. Generate cover image.
4. Generate 6-slide deck.

## P2 - Only If Time Remains

1. Run SG/US small live comparison.
2. Add hosted GitHub Pages.
3. Add evidence auditor wrapper.

## Recommended Demo Sequence

1. Open demo page.
2. State problem in one sentence.
3. Run `python scripts/replay_demo.py`.
4. Show manifest and report.
5. If available, show fresh Bright Data smoke output.
6. Show architecture files.
7. Close with hotel + regulator business value.

## Best One-Liner

```text
ShadowBuyer is a Bright Data-powered audit agent that turns volatile hotel
offer pages into screenshot-backed evidence packages for hotel revenue teams
and regulatory transparency reviewers.
```

## Best Technical Line

```text
The system does not return a scraped row. It returns a verifiable evidence
package: HTML, screenshot, target crop, hashes, manifest, extraction provenance,
and statistical review.
```

## Best Business Line

```text
Hotels can use it to audit OTA display parity, and regulators can use it to
review fee-transparency patterns without overclaiming legal conclusions.
```

## Hard Stop Rules

- Do not run multi-country live capture before US-only smoke passes.
- Do not spend more than 90 minutes debugging live Booking during demo prep.
- Do not make more planning docs before building `demo/index.html`.
- Do not show secret values on screen.
- Do not claim a fresh Bright Data run unless it actually happened.
- Do not claim legal discrimination.

## Current Score

| Dimension | Score | Reason |
| --- | ---: | --- |
| Technology substance | 8/10 | strong evidence chain and tests |
| Bright Data proof | 7/10 | US geo preflight passed; Booking capture dirty/unverified |
| Presentation readiness | 8/10 | demo page, cover, deck, and video script ready |
| Business value | 8/10 | hotel + regulator wedge is strong |
| Originality | 8/10 | evidence package framing is differentiated |
| Demo reliability | 6/10 | replay reliable, live path unverified |

Priority:

```text
raise Bright Data proof and presentation readiness, not architecture complexity
```
