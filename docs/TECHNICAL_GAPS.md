# ShadowBuyer Technical Gap List

Last updated: 2026-05-26

This file tracks what is still missing technically for the Bright Data Web Data
UNLOCKED Hackathon. It separates demo-critical work from nice-to-have polish.

## Current Verified State

- Core audit pipeline exists: Coordinator -> Workers -> ExtractionReviewer -> AuditReviewer.
- Bright Data integration code exists for API/proxy paths through `UnlockerClient`.
- Country-targeted SuperProxy username mutation exists and is covered by tests.
- Geo preflight contract exists through `lumtest.com/myip.json`.
- Raw HTML, screenshots, target-block crops, manifest, report, and hashes are modeled.
- Offline replay works from included example artifacts:
  - command: `python scripts/replay_demo.py`
  - example: SG/US `20/20` clean captures, `20` target-block crops, repeated
    sampling, condition gate
- Test status: `101 passed, 2 warnings`.
- Compile status: `python -m compileall -q src scripts tools` passed.
- Secret-safe env checker exists: `python scripts\check_brightdata_env.py`.
- Judge-facing demo, cover image, slide deck, and video script are ready.
- Live smoke `smoke-20260526T044328Z` passed US geo preflight but preserved
  Booking capture as dirty/unverified timeout evidence.
- Four-country live probe `audit-20260526T095232Z` covered US/SG/GB/DE once per
  country: `4/4` geo passed, `4/4` clean captures, HTML/screenshot/price
  integrity hashes OK. It is single-sample live capability evidence, not a
  statistical conclusion (`repeated_sampling_used=false`,
  `primary_p_value=null`).

## Pre-Mortem Judgment

The project is not blocked by missing architecture. It is now blocked by final
submission logistics:

1. public GitHub repo
2. hosted application URL
3. final recorded/uploaded video
4. optional stronger clean live target

Do not add new architecture until these submission logistics are closed.

## P0 - Must Fix Before Live Demo

### 1. Bright Data credentials must be loaded locally

Status: done

Evidence:

- Bright Data API key has been received.
- Account/API access was locally validated without printing secrets.
- Web Unlocker REST succeeded against a Bright Data geo test endpoint.
- `F:\shadowbuyer-hackathon\.env` exists locally and is ignored by git.

Why it matters:

- Official hackathon submissions must prove Bright Data usage.
- Offline replay is useful, but final demo should show fresh Bright Data proof
  if the target site cooperates.

Next action: do not print or commit `.env`.

### 2. Live smoke has been rerun in the hackathon repo

Status: Bright Data proof passed; Booking capture preserved as dirty evidence

Command:

```bash
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

Result:

- experiment id: `smoke-20260526T044328Z`
- report id: `d4025b39-9904-4b94-8c95-5f2d284155be`
- country: `US`
- Bright Data REST API path enabled with active unblocker zone
- geo preflight passed: expected `US`, observed `US`
- manifest path: `artifacts\runs\smoke-20260526T044328Z\evidence_manifest_20260526T044533165239Z_f7c9a9d5.json`
- report written under local `artifacts\runs\smoke-20260526T044328Z`
- capture status: dirty/unverified because Booking fetch timed out inside the
  bounded smoke window
- clean evidence count: `0`
- failed or unverified count: `1`
- label: `insufficient_data`

Interpretation:

This is acceptable for Bright Data sponsor proof because the live account,
REST path, active zone, and US exit preflight were exercised from this repo. It
is not clean Booking evidence, so the submission should pair it with the
offline replay package for the full evidence-chain demo.

### 3. Demo application URL is not ready

Status: pending

Ready local file:

- `demo/index.html`

Still needed:

- hosted URL through GitHub Pages, Netlify, or equivalent.

### 4. Official submission assets are mostly ready

Status: ready except hosted URL, public repo, and final video upload

Ready:

- cover image
- slide presentation
- video script
- short and long descriptions
- tags and track mapping

Still needed:

- recorded video file / upload
- public GitHub repository
- application URL

## P1 - High-Value Technical Polish

Only start P1 after P0 live smoke or replay-first demo page is ready.

### 1. One-command demo runner

Create a script that chooses the safest path:

```bash
python scripts/demo_all.py
```

Suggested behavior:

1. print environment readiness without secrets
2. run `python scripts/replay_demo.py`
3. optionally run a Bright Data smoke if `.env` exists
4. print paths to manifest/report/status page

### 2. Secret-safe credential checker

Create:

```bash
python scripts/check_brightdata_env.py
```

It should print only:

- whether API key is present
- whether proxy username/password are present
- whether zone is present
- whether country targeting appears configured

It must never print secret values.

### 3. Evidence auditor demo command

Existing tooling should be wrapped for judges:

```bash
python tools/evidence_auditor.py --manifest examples/evidence_manifest_...
```

If the existing tool has a different interface, add a small wrapper rather than
changing core code.

### 4. Track 3 infrastructure framing

The code already has infrastructure features, but README and slides should
explicitly name them:

- retry attempt preservation
- geo contamination gate
- append-only audit log
- screenshot hash verification
- target-block visual QA
- local/offline replay package

## P2 - Optional Wins

### 1. Live multi-country run

Only run if P0 smoke is stable. Do not burn time fighting live Booking behavior
if replay is already strong enough for judging.

### 2. Hosted static demo

Options:

- GitHub Pages
- Netlify
- local file shown in recording

### 3. Cover image

Create one clean visual:

```text
ShadowBuyer
Live Web Audit Agent
Hotel pricing + regulatory transparency
Powered by Bright Data
```

### 4. Slide deck

Use 6 slides:

1. problem
2. why Bright Data
3. agent architecture
4. evidence package
5. hotel + regulator business value
6. demo and next steps

## Technical Risk Register

| Risk | Severity | Mitigation |
| --- | --- | --- |
| Bright Data live proof | Done | API key + active zone configured, geo preflight passed |
| Booking live capture timed out in smoke | P0 | Use replay for full evidence demo; optionally retry with longer window after submission assets are stable |
| Booking live page changes | P0 | Use replay demo as stable fallback |
| Local env imports wrong `shadowbuyer` package | Fixed | `tests/conftest.py` forces local `src/` |
| Evidence writes to old research repo | Fixed | defaults now use local `artifacts/` |
| Official track framing stale in older docs | P1 | Use Track 1 + Track 2 + Track 3 mapping |
| Too much research language | P1 | Lead with hotel buyer + regulator workflow |

## Stop Rules

- Do not print Bright Data secrets.
- Do not claim legal discrimination.
- Do not claim live capability unless a fresh smoke run passes in this repo.
- Do not spend time on multi-country live capture until the US-only smoke works.
- Do not mutate raw example evidence artifacts.
