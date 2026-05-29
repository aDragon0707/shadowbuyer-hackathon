# ShadowBuyer Project Framework

Last updated: 2026-05-26

This is the source-of-truth architecture brief for the Bright Data Web Data
UNLOCKED Hackathon.

## 1. Project Positioning

ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent.

The product does not try to be a generic scraper. It turns volatile public web
pages into an audit package:

- controlled country or region experiment
- Bright Data-backed public web access
- raw HTML and rendered screenshot evidence
- target-offer visual crop
- HTML + screenshot + SHA-256 evidence and append-only audit log
- extraction provenance
- statistical review
- explicit claim boundary
- replayable evidence package

The strongest hackathon story is:

> AI agents should not only access the live web. They should be able to prove
> what they saw, where they saw it from, and what conclusions the evidence can
> safely support.

The first demo wedge is price and fee transparency because it is the clearest
Bright Data travel use case. The underlying Booking source system already covers
broader offer signals: availability / inventory, promotions and Genius deals,
cancellation policy, breakfast, payment conditions, target-offer hashing, and
visual evidence. See `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`.

## 2. Official Hackathon Fit

Official page:

<https://lablab.ai/ai-hackathons/brightdata-ai-agents-web-data-hackathon>

The hackathon asks teams to design and ship an application, agent, or data
system that uses Bright Data to access the live public web reliably and at
scale. It also says projects may span multiple tracks, and demonstrable Bright
Data product usage is required.

### Primary Track: UNLOCKED - AGENT

ShadowBuyer keeps a 1-3-1 research spine for normal audit runs:

- one Coordinator defines the experiment
- a conservative default of three Workers collects country-targeted public web
  evidence
- reviewer agents extract, compare, and report

For the hackathon country probe only, the Worker pool may fan out to four
workers for a US/SG/GB/DE single-sample live expansion probe. That exception
does not replace repeated sampling for statistical audit claims.

### Secondary Track: UNLOCKED - INTELLIGENCE

Each run becomes AI-ready intelligence:

- structured manifest
- report JSON
- repeated-sampling summary
- target-offer extraction
- statistical test results
- methodology notes

### Secondary Track: UNLOCKED - INFRASTRUCTURE

ShadowBuyer is also infrastructure:

- Bright Data routing
- geo preflight
- retry preservation
- screenshot verification
- structural DOM hashing
- append-only audit logs
- replay packages

## 3. User And Buyer Map

### Hotel Revenue Teams

Need:

- audit how OTA pages display the same room/rate
- compare taxes, fees, price display, and conditions across markets
- produce evidence for partner escalation

ShadowBuyer value:

- screenshot-backed OTA display audit
- target-offer crop for fast human review
- report with a claim boundary and exact artifacts

### Regulators / Policy Teams

Need:

- inspect consumer-facing fee transparency
- avoid weak legal overclaims
- preserve evidence for methodology review

ShadowBuyer value:

- repeated public-page evidence
- clean/dirty sample separation
- conservative wording and statistics

### Enterprise AI / Data Infrastructure Teams

Need:

- reliable live web data pipeline
- less maintenance than ad hoc scraping
- traceability for downstream AI systems

ShadowBuyer value:

- Bright Data-backed capture layer
- structured output
- replay and lineage hooks

## 4. Runtime Architecture

```text
Experiment CLI / Demo Runner
        |
        v
+--------------------+
| Coordinator        |
| - experiment id    |
| - countries        |
| - fingerprint      |
| - sampling window  |
| - dispatch jitter  |
+---------+----------+
          |
          v
+---------+----------+     Bright Data
| Worker pool        | --> Web Unlocker / SuperProxy / Browser path
| default 3 workers  |
| 4 for country probe|
| stateless capture  |
+---------+----------+
          |
          v
+--------------------+
| Evidence Storage   |
| - raw HTML         |
| - screenshot PNG   |
| - target crop      |
| - SHA-256 hashes   |
| - JSON sidecars    |
| - audit JSONL      |
+---------+----------+
          |
          v
+--------------------+
| ExtractionReviewer |
| - same-offer block |
| - price lenses     |
| - fee/tax fields   |
| - provenance       |
+---------+----------+
          |
          v
+--------------------+
| AuditReviewer      |
| - aggregates       |
| - condition gate   |
| - statistical test |
| - claim boundary   |
+---------+----------+
          |
          v
+--------------------+       +--------------------+
| Report + Manifest  | ----> | Neo4j loader       |
| canonical output   |       | downstream only    |
+--------------------+       +--------------------+
```

## 5. Repository Map

| Path | Role |
| --- | --- |
| `src/shadowbuyer/main.py` | CLI entry point, smoke/live runs, geo preflight |
| `src/shadowbuyer/config.py` | `.env` backed settings and Bright Data config |
| `src/shadowbuyer/net/unlocker.py` | Bright Data REST/proxy client and country targeting |
| `src/shadowbuyer/net/renderer.py` | Playwright screenshot capture |
| `src/shadowbuyer/agents/coordinator.py` | experiment orchestration |
| `src/shadowbuyer/agents/worker.py` | capture worker |
| `src/shadowbuyer/agents/extraction_reviewer.py` | evidence-to-observation review |
| `src/shadowbuyer/agents/audit_reviewer.py` | aggregate/statistical review |
| `src/shadowbuyer/storage/evidence.py` | artifact persistence and SHA-256 hashes |
| `src/shadowbuyer/stats/tests.py` | statistical routines |
| `src/shadowbuyer/demo_replay.py` | offline replay summary |
| `scripts/replay_demo.py` | judge-safe replay command |
| `examples/` | stored manifest/report example package |
| `docs/` | hackathon operating docs |
| `demo/index.html` | judge-facing static demo |
| `demo/hackathon_status.html` | internal status board |
| `docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md` | Booking source-system capability audit |

## 6. Current Verified State

- Tests passed: `101 passed, 2 warnings`.
- SG/US offline replay works: `python scripts/replay_demo.py`; it remains the
  primary evidence package with `20/20` clean evidence captures, repeated sampling, and a
  condition gate.
- Bright Data `.env` is configured locally and ignored by git.
- Secret-safe env checker exists: `python scripts\check_brightdata_env.py`.
- Active Bright Data products detected locally include unblocker, browser API,
  and rotating proxy style zones.
- Web Unlocker REST and US geo preflight were validated through an active
  unblocker zone.
- Live smoke id: `smoke-20260526T044328Z`.
- Booking live capture timed out and was preserved as a dirty / timeout / blocked / geo-mismatched sample, not clean evidence.
- Four-country live probe id: `audit-20260526T095232Z`.
- Four-country probe result: US/SG/GB/DE, one capture per country, `4/4` geo
  passed, `4/4` clean evidence captures, HTML + screenshot + SHA-256/price integrity hashes OK.
  It is a single-sample live expansion probe, not a statistical conclusion
  (`repeated_sampling_used=false`, `primary_p_value=null`).
- Source `F:\booking` capability audit confirms implemented support for price,
  taxes/fees, inventory, promotions/Genius, cancellation, breakfast, payment
  conditions, screenshots, SHA-256 hashes, and condition gates.
- Judge-facing `demo/index.html`, cover image, slide deck, and video script are
  ready.
- Public repo, hosted application URL, and final video upload are pending.

## 7. Claim Boundary

Allowed:

- "screenshot-backed public web evidence"
- "country-targeted transparency audit"
- "bounded consumer-facing price and fee presentation differences"
- "Booking market transparency evidence across price, fee, promotion,
  inventory, and condition lenses"
- "replayable evidence package"
- "methodology-aware AI agent"

Avoid:

- "legal discrimination"
- "litigation-ready proof"
- "broad platform conclusion"
- "always bypasses blocking"
- "guaranteed real-time capture"
- "global coverage across every hotel or country"
