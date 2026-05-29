# ShadowBuyer

**Booking market transparency evidence agent for live travel audits.**

ShadowBuyer uses Bright Data infrastructure to run controlled cross-country web
audits: one coordinator, a conservative default of three country-targeted
workers, and a reviewer layer that turns raw web evidence into tamper-evident
disparity reports. The hackathon country probe can fan out to four workers for
a US/SG/GB/DE single-sample live expansion probe.

The hackathon thesis is simple: AI agents should not only access the live web.
They should produce evidence that a business, regulator, hotel group, or
research team can actually trust.

## Why Bright Data Wins Here

Booking pages are dynamic, geo-sensitive, and difficult to audit with a naive
agent. Bright Data provides the country-targeted live web access and geo
preflight needed to make the run credible. ShadowBuyer turns that access into
screenshot-backed, SHA-256-verifiable evidence rather than disposable scrape
rows.

## Evidence Receipt

- Main evidence: SG/US replay with `20/20` clean captures, repeated sampling,
  screenshots, target crops, hashes, and a condition gate.
- Live proof: US/SG/GB/DE `4/4` clean single-sample expansion proof; useful for
  Bright Data fan-out, not for statistical inference.
- Claim boundary: bounded consumer-facing transparency evidence; no legal
  finding and no broad platform claim.
- Default recording command: `python scripts\demo_all.py`.
- Optional live rerun: `python scripts\demo_all.py --include-live`; avoid it in
  the final take unless you accept live volatility and preserve any dirty result.

## Hackathon Fit

This project targets the [Bright Data Web Data UNLOCKED Hackathon](https://lablab.ai/ai-hackathons/brightdata-ai-agents-web-data-hackathon).

Hackathon operating docs start at [docs/START_HERE.md](docs/START_HERE.md).
AI agents should start at [AGENTS.md](AGENTS.md), then
[docs/AI_START_HERE.md](docs/AI_START_HERE.md). Those files are the minimal
handoff path and prevent repeated broad repo scans.

Current D-Day operating docs:

- [docs/AI_START_HERE.md](docs/AI_START_HERE.md)
- [docs/PROJECT_FRAMEWORK.md](docs/PROJECT_FRAMEWORK.md)
- [docs/TASK_BOARD.md](docs/TASK_BOARD.md)
- [docs/D_DAY_EXECUTION_PLAN.md](docs/D_DAY_EXECUTION_PLAN.md)
- [docs/BRIGHTDATA_VALIDATION.md](docs/BRIGHTDATA_VALIDATION.md)

- **Primary track: UNLOCKED - AGENT**
  Multi-agent live-web workflow that fetches, renders, extracts, reasons, and
  synthesizes across geo-targeted public pages.
- **Secondary track: UNLOCKED - INTELLIGENCE**
  Structured, AI-ready audit evidence with repeated sampling, statistical
  review, manifests, and downstream lineage hooks.
- **Secondary track: UNLOCKED - INFRASTRUCTURE**
  Retry metadata, geo preflight, proxy routing, DOM subtree hashing, visual QA,
  and append-only audit logs make the data pipeline defensible rather than
  one-off scraping.

Bright Data integration is required by the hackathon. ShadowBuyer demonstrates
Web Unlocker / SuperProxy country routing, geo preflight, and JavaScript page
rendering for public e-commerce pages.

Judging fit:

- **Application of Technology:** Bright Data-backed live web access, evidence
  persistence, visual verification, statistical review.
- **Presentation:** offline replay, demo assets, and a clear hotel + regulator
  story.
- **Business Value:** hotel revenue teams can audit OTA display parity;
  regulators and policy teams can audit fee-transparency and travel-market
  transparency patterns.
- **Originality:** the project is not a generic scraper. It is an evidence
  package generator with a claim boundary.

## Problem

Modern commerce pages are dynamic, localized, and difficult for agents to audit:

- bot detection and rate limits break naive agents
- JavaScript rendering hides final user-visible state
- prices, taxes, fees, inventory, promotions, and conditions can differ by
  geography
- one screenshot or one HTML dump is not enough evidence
- raw scraped output is hard to defend after the fact

ShadowBuyer solves the harder version of the problem: it captures raw HTML and
rendered screenshots together, records SHA-256 for every artifact, preserves failed samples,
and reports only what the evidence supports.

## Architecture

```text
                    +-------------+
                    | Coordinator |
                    | experiment  |
                    | fingerprint |
                    | dispatch    |
                    +------+------+
                           |
          +----------------+----------------+---------------+
          |                |                |               |
   +------+-----+   +------+-----+   +------+-----+  +------+-----+
   | Worker SG  |   | Worker US  |   | Worker GB  |  | Worker DE  |
   | BrightData |   | BrightData |   | BrightData |  | BrightData |
   | render+hash|   | render+hash|   | render+hash|  | render+hash|
   +------+-----+   +------+-----+   +------+-----+  +------+-----+
          |                |                |               |
          +----------------+----------------+---------------+
                           |
                    +------+------+
                    | Reviewers   |
                    | extraction  |
                    | statistics  |
                    | report      |
                    +-------------+
```

1. **Coordinator** creates the bounded experiment, canonical fingerprint, and
   dispatch-only jitter.
2. **Workers** fetch through Bright Data country-targeted routing, render the
   returned page, and emit paired HTML + screenshot evidence. The default
   research topology stays conservative at three workers; the hackathon
   four-country probe uses four workers as a bounded live-capability exception.
3. **ExtractionReviewer** finds same-offer DOM blocks, extracts price/tax/fee,
   promotion, cancellation, breakfast, and condition fields, and carries
   screenshot provenance forward.
4. **AuditReviewer** aggregates repeated samples, runs non-parametric and
   parametric tests, gates condition equivalence, and writes a claim-boundary
   report.
5. **Neo4j loader** is downstream only. It ingests lineage after report
   persistence and never blocks the capture/review path.

## Bright Data Usage

| Product | Role in ShadowBuyer |
| --- | --- |
| Web Unlocker / request API | Fetch public pages through a managed unblocking path |
| SuperProxy / Proxies | Country-targeted routing, with automatic username targeting tokens |
| Scraping Browser style rendering | Playwright rendering for dynamic public pages |
| SERP API | Future discovery path for candidate offers and market monitoring |

Geo preflight is a hard gate by default. Before a Booking audit, the system
checks the exit country using `lumtest.com/myip.json`. If the observed country
does not match the target country, the run refuses to label those samples as
clean evidence.

## Evidence Chain

Every sample is designed to be auditable:

```text
raw HTML bytes + SHA-256
rendered screenshot PNG + SHA-256
optional target-offer crop + SHA-256
structural DOM subtree SHA-256 hashes
capture sidecar JSON
extraction JSON with price_integrity_hash
append-only audit JSONL
evidence manifest JSON + SHA-256 sidecar
report JSON + SHA-256 sidecar
```

The screenshot is the visual anchor. HTML supports extraction and replay, but a
contradictory rendered visual state must be explicitly reviewed rather than
silently overwritten by machine-readable text.

## Booking Signal Coverage

The original `F:\booking` research system already supports more than displayed
price comparison. It includes fields, reviewers, tools, and tests for:

- displayed price, gross estimate, and base-rate estimate
- included and excluded taxes / fees
- availability and inventory signatures
- promotions, discounts, Genius / member-style deals
- cancellation policy, breakfast, and payment / prepayment conditions
- same-offer target block hash and visual crop

The hackathon package uses price and fee transparency as the first demo wedge
because it is the cleanest Bright Data travel use case. See
[docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md](docs/BOOKING_SOURCE_CAPABILITY_AUDIT.md)
for the source-system capability audit.

## Statistical Layer

- Mann-Whitney U: primary two-country non-parametric test
- Welch's t-test: parametric two-country comparison when assumptions permit
- Kruskal-Wallis H: three-or-more-country non-parametric comparison
- One-way ANOVA: three-or-more-country parametric comparison
- Shapiro-Wilk normality gate where sample counts permit
- Three price lenses: displayed price, gross estimate, base-rate estimate

Dirty / timeout / blocked / geo-mismatched, unmatched, or null-price samples stay in the manifest.
They are excluded from price distribution tests but never silently dropped.

## Example Result

The included example data comes from a same-offer Booking audit pattern inspired
by the original `F:\booking` research system.

For the Grand Luxe target offer, repeated bounded sampling produced verified
same-offer evidence across countries. The key product claim is not "legal
discrimination." The safer and stronger claim is:

> ShadowBuyer can repeatedly measure consumer-facing price and fee-transparency
> differences for the same public offer under controlled country exits, with
> screenshot-backed evidence and explicit methodology notes.

See `examples/` for a report JSON and evidence manifest. See `demo/` for
presentation material and sample audit outputs.

Judge-facing demo assets:

- [demo/index.html](demo/index.html)
- [demo/shadowbuyer-cover.png](demo/shadowbuyer-cover.png)
- [demo/ShadowBuyer_Hackathon_Deck.pptx](demo/ShadowBuyer_Hackathon_Deck.pptx)
- [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md)
- [scripts/final_submission_check.py](scripts/final_submission_check.py)

## Quickstart

### Install

```bash
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

### Configure

```bash
cp .env.example .env
```

Set either:

```bash
BRIGHTDATA_API_KEY=...
```

or:

```bash
BRIGHTDATA_USERNAME=brd-customer-<CUSTOMER_ID>-zone-<ZONE_NAME>
BRIGHTDATA_PASSWORD=...
BRIGHTDATA_ZONE=<ZONE_NAME>
```

### Run tests without Bright Data credentials

```bash
python -m pytest -q
python -m compileall -q src scripts tools
```

Current verification: **101 passed, 2 warnings**.

### Technical gaps before live demo

See [docs/TECHNICAL_GAPS.md](docs/TECHNICAL_GAPS.md).

Current P0 gaps:

- Bright Data API access is configured locally in ignored `.env`.
- SG/US replay remains the primary evidence: `20/20` clean evidence captures with
  repeated sampling and a condition gate.
- Four-country live probe `audit-20260526T095232Z` covered US/SG/GB/DE once per
  country: `4/4` geo passed, `4/4` clean evidence captures, and HTML + screenshot + SHA-256/price
  integrity hashes were OK. This is a single-sample live expansion probe, not
  a statistical conclusion (`repeated_sampling_used=false`,
  `primary_p_value=null`).
- Judge-facing demo page, cover image, slide deck, and video script are ready.
- Public repo, hosted application URL, and final video upload are still pending.

### Replay the included example without credentials

```bash
python scripts/replay_demo.py
```

This prints a judge-friendly summary from `examples/`: clean capture count,
target-block visual crop count, price lenses, statistical labels, condition
gate, and claim boundary.

### Run the judge demo sequence

```powershell
python scripts\demo_all.py
```

This runs the secret-safe readiness checks and the stable SG/US replay package.
Use `python scripts\demo_all.py --include-live` only when you intentionally want
to rerun the optional single-sample four-country live probe.

Before recording or submitting, run:

```powershell
python scripts\final_submission_check.py
```

### Run a smoke audit

Use the repo-local wrapper so this checkout's `src` package is imported first.

```powershell
python scripts\run_live_audit.py --smoke-test --disable-neo4j
```

### Run a multi-country audit

```powershell
python scripts\run_live_audit.py `
  --countries US,SG,GB,DE `
  --repetitions 1 `
  --max-workers 4 `
  --target-room-title "Grand Luxe Family Queen Room with Sofa Bed" `
  --target-url "https://www.booking.com/hotel/us/the-plaza.en-gb.html" `
  --disable-neo4j
```

Use `--repetitions 10` or another repeated-sampling plan for statistical audit
runs. The four-country command above is the live probe shape, so its report must
keep `repeated_sampling_used=false` and `primary_p_value=null`.

## Demo Story

For a five-minute hackathon demo:

1. Show the problem: agents can scrape pages, but businesses need evidence.
2. Run or replay a small audit: coordinator -> country workers -> reviewers.
3. Open the manifest: HTML, screenshot, target crop, SHA-256 hashes, dirty sample status.
4. Show the report: repeated sampling, p-values where valid, fee-transparency
   caveats, and no legal overclaim.
5. Close with the business value: compliance monitoring, hotel revenue teams,
   OTA transparency audits, policy research, and enterprise web-data QA.

## Project Structure

```text
src/shadowbuyer/
  agents/       Coordinator, Worker, ExtractionReviewer, AuditReviewer
  models/       Pydantic contracts for experiments, captures, extraction, reports
  net/          Bright Data client, renderer, URL and geo diagnostics
  stats/        FX normalization and statistical tests
  storage/      Tamper-evident persistence and append-only audit log
  graph/        Downstream Neo4j lineage ingestion
  rag/          DOM chunking, retrieval, LLM extraction hooks
tests/          Regression tests for contracts, routing, stats, storage, review
tools/          Evidence auditing, proxy heartbeat, DOM and stats utilities
scripts/        Report and demo artifact generators
demo/           One-pagers, executive summaries, sample reports
examples/       Example manifest and report JSON
```

## Claim Boundaries

ShadowBuyer reports bounded, consumer-facing audit signals. It does not claim:

- legal discrimination
- broad platform conclusions from one run
- base-rate differences when tax/fee evidence is incomplete
- clean evidence from dirty / timeout / blocked / geo-mismatched samples
- statistical significance from one-shot observations

This boundary is part of the product. It is what makes the system credible.

## License

MIT
