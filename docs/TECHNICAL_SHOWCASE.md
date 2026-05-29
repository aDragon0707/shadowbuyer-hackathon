# ShadowBuyer Technical Showcase

This document maps technical claims to local files and demo talking points.

For the relationship with the original Booking research system, also read
`docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md`. The important correction is that
ShadowBuyer is not limited to price scraping: the source system already covers
price, tax/fee display, inventory, promotion/Genius, cancellation, breakfast,
payment-condition, screenshot, hash, and same-offer condition gates.

## 1. Bright Data-backed Live Web Access

### What to show

ShadowBuyer uses Bright Data as the public-web access layer, not as an optional
side dependency.

### Code references

- `src/shadowbuyer/net/unlocker.py`
- `src/shadowbuyer/main.py`
- `tests/test_unlocker_country_routing.py`

### Talking points

- supports REST API and SuperProxy-style paths
- applies country targeting per request
- supports ZIP/postal targeting for local-market audits
- strips forced currency URL parameters so country routing can reveal native
  display behavior

### Demo proof

After API key arrives:

```bash
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

## 2. Geo Preflight Gate

### What to show

Before Booking capture, the system verifies exit geography. If country mismatch
occurs, the run refuses to label samples as clean evidence.

### Code references

- `src/shadowbuyer/main.py`
- `src/shadowbuyer/models/metadata.py`
- `tests/test_geo_preflight.py`

### Talking points

- prevents contaminated geo samples from becoming clean evidence
- writes preflight records into report and manifest
- supports regulator-grade methodology notes

## 3. 1-3-1 Agent Topology

### What to show

The system is an actual multi-agent workflow:

```text
1 Coordinator -> up to 3 Workers -> Reviewer layer
```

### Code references

- `src/shadowbuyer/agents/coordinator.py`
- `src/shadowbuyer/agents/worker.py`
- `src/shadowbuyer/agents/extraction_reviewer.py`
- `src/shadowbuyer/agents/audit_reviewer.py`

### Talking points

- Coordinator owns canonical fingerprint
- Workers are stateless and do capture only
- ExtractionReviewer turns evidence into structured observations
- AuditReviewer runs statistical and condition-equivalence gates

## 4. Visual Evidence First

### What to show

Each clean sample requires raw HTML and screenshot evidence. The screenshot is
the visual anchor.

### Code references

- `src/shadowbuyer/net/renderer.py`
- `src/shadowbuyer/models/capture.py`
- `src/shadowbuyer/storage/evidence.py`
- `tests/test_storage.py`
- `tests/test_target_offer_block.py`

### Talking points

- raw HTML supports extraction and replay
- full-page screenshot anchors the user-visible state
- target-block crop supports quick visual QA
- missing screenshot keeps the sample dirty or unverified

## 5. Tamper-Evident Evidence Chain

### What to show

ShadowBuyer writes artifacts and hashes instead of returning a fragile scraped
row.

### Code references

- `src/shadowbuyer/storage/evidence.py`
- `src/shadowbuyer/models/report.py`
- `examples/evidence_manifest_20260427T103325962668Z_65435faf.json`

### Talking points

- raw HTML SHA-256
- screenshot SHA-256
- target-block crop SHA-256
- manifest SHA-256
- report SHA-256 sidecar
- append-only audit JSONL
- price integrity hash binds extracted price back to evidence

## 6. Structural DOM Hashing

### What to show

The system avoids naive whole-document text hashing. It hashes evidence-bearing
subtrees for deduplication and provenance.

### Code references

- `src/shadowbuyer/rag/chunker.py`
- `src/shadowbuyer/models/capture.py`
- `tests/test_hashing.py`

### Talking points

- Booking-like DOMs are volatile
- evidence-bearing subtrees are more stable than whole documents
- repeated identical offer blocks can avoid unnecessary LLM work

## 7. Booking Signal Lenses Beyond Price

### What to show

The same evidence contract can audit multiple Booking travel-intelligence
signals. The hackathon demo starts with price / fee transparency, but the source
system already contains broader signal extraction.

### Source references

- `F:\booking\src\shadowbuyer\models\extraction.py`
- `F:\booking\src\shadowbuyer\agents\extraction_reviewer.py`
- `F:\booking\src\shadowbuyer\agents\audit_reviewer.py`
- `F:\booking\tools\choice_inventory_audit.py`
- `F:\booking\tests\test_target_offer_block.py`

### Supported lenses

- displayed price, gross estimate, base-rate estimate
- included / excluded taxes and fees
- availability and inventory signatures
- scarcity messages and room inventory blocks
- promotions, discounts, Genius / member deals
- cancellation policy
- breakfast included
- payment / prepayment conditions
- same-offer target block match status

### Talking points

- This is not a one-field scraper.
- Price / fee transparency is the strongest recording wedge.
- Availability, promotion, and condition lenses make the system relevant to
  travel intelligence and regulatory review.
- All lenses still obey the same claim boundary: null is better than guessing.

## 8. Statistical Review

### What to show

The reviewer supports non-parametric and parametric inference, but defaults to
conservative non-parametric interpretation.

### Code references

- `src/shadowbuyer/stats/tests.py`
- `src/shadowbuyer/agents/audit_reviewer.py`
- `tests/test_stats.py`
- `tests/test_stats_robustness.py`

### Talking points

- Mann-Whitney U for two-country non-parametric comparison
- Welch's t-test where assumptions permit
- Kruskal-Wallis and ANOVA for 3+ countries
- failed/null samples are preserved and excluded from price tests
- condition-equivalence gate prevents overinterpretation

## 9. Offline Replay Package

### What to show

Judges can understand the evidence package even without live credentials.

### Code references

- `src/shadowbuyer/demo_replay.py`
- `scripts/replay_demo.py`
- `tests/test_demo_replay.py`

### Command

```bash
python scripts/replay_demo.py
```

### Talking points

- replay is not fake data
- it reads stored manifest/report artifacts
- it now surfaces non-price Booking lenses: tax/fee status, cancellation,
  breakfast, promotions, price basis, and condition gate details
- it is the fallback for unstable live web demos
- production systems need replayable evidence for audit and review

## 10. Optional Screenshot AI Reviewer

### What to show

Screenshot AI is a review layer, not the evidence source of truth. The
screenshot itself remains the visual anchor; the AI reviewer can later add a
second-pass explanation over the target crop or full-page screenshot.

### Code references

- `src/shadowbuyer/config.py`
- `src/shadowbuyer/rag/llm.py`
- `scripts/check_ai_review_env.py`
- `tests/test_ai_review_env.py`

### Configuration

```bash
SCREENSHOT_AI_ENABLED=false
SCREENSHOT_AI_PROVIDER=disabled
SCREENSHOT_AI_MODEL=
SCREENSHOT_AI_BASE_URL=
SCREENSHOT_AI_API_KEY=
```

### Talking points

- disabled by default, so replay and live smoke do not need an AI vision API
- keys stay in `.env`, never in docs, demo HTML, screenshots, or logs
- readiness check reports only presence and lengths
- when enabled later, null remains better than guessing

## 11. Downstream Lineage Hook

### What to show

Neo4j ingestion exists as a downstream hook but does not block capture/review.

### Code references

- `src/shadowbuyer/graph/loader.py`
- `src/shadowbuyer/graph/neo4j_models.py`
- `tests/test_review_fixes.py`

### Talking points

- graph lineage is useful for enterprise data systems
- it stays out of the synchronous evidence capture path
- failed graph writes should not destroy captured evidence

## 12. Why This Is Not Just Scraping

Generic scraper:

- fetch page
- parse price
- return row

ShadowBuyer:

- controlled experiment
- Bright Data country routing
- geo preflight
- raw HTML + screenshot
- hashes
- target-block crop
- extraction provenance
- multiple Booking offer lenses: price, tax/fee, inventory, promotion, condition
- repeated sampling
- statistical review
- claim boundary
- replay package

This is the core technical story for judges.
