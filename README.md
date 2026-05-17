# ShadowBuyer

**AI Agent-powered cross-border e-commerce price transparency audit system.**

Built on Bright Data infrastructure. One coordinator, three workers, one reviewer — a multi-agent pipeline that collects simultaneous pricing evidence across countries, extracts structured data with visual proof, and produces statistically rigorous disparity reports with tamper-evident evidence chains.

---

## The Problem

Every AI agent that touches e-commerce hits the same wall: **bot detection, JavaScript rendering, geo-blocks, rate limits, stale data**. Worse, platforms like Booking.com show different prices, taxes, and conditions to users in different countries — and nobody can prove it systematically.

ShadowBuyer solves both: reliable web data access *and* structured audit evidence.

---

## Architecture: 1-3-1 Agent Topology

```
                    ┌─────────────┐
                    │ Coordinator │  ← Experiment design, dispatch, orchestration
                    └──────┬──────┘
           ┌───────────────┼───────────────┐
    ┌──────┴──────┐ ┌──────┴──────┐ ┌──────┴──────┐
    │  Worker SG  │ │  Worker US  │ │  Worker GB  │  ← Bright Data proxy fetch + Playwright render
    └──────┬──────┘ └──────┬──────┘ └──────┬──────┘
           └───────────────┼───────────────┘
                    ┌──────┴──────┐
                    │  Reviewer   │  ← Extraction + Statistical audit
                    └─────────────┘
```

1. **Coordinator** designs the experiment, builds canonical request context, dispatches targets in round-robin across countries
2. **Workers** fetch each target URL through Bright Data country-targeted proxies, capture raw HTML + full-page screenshots via Playwright, compute SHA-256 content hashes
3. **ExtractionReviewer** parses DOM for price, taxes/fees, cancellation policy, breakfast inclusion, promotions — with visual-evidence-first priority
4. **AuditReviewer** aggregates per-country, runs Mann-Whitney U / Kruskal-Wallis / ANOVA, gates on condition equivalence, produces the disparity report

---

## Bright Data Integration

| Product | How We Use It |
|---------|---------------|
| **Web Unlocker** | REST API + SuperProxy dual-path; country-targeted routing (SG/US/GB/DE) |
| **Proxies** | Residential IPs with session pinning; geo-preflight verification on every run |
| **Scraping Browser** | Playwright headful rendering for JavaScript-heavy Booking.com pages |
| **SERP API** | Reserved for search-result price discovery (future track) |

Geo-preflight hard gate: every proxy exit node is verified via `lumtest.com/myip.json` before any data collection. Mismatched country → `RuntimeError`, sample excluded.

---

## Evidence Chain (Tamper-Evident)

Every sample produces a cryptographically verifiable record:

```
Raw HTML (+ SHA-256)
  + Full-page screenshot PNG (+ SHA-256)
  + Target-block crop screenshot (+ SHA-256)
  → content_hash = SHA-256(html_hash || screenshot_hash)
  → ExtractionResult with price_integrity_hash
  → Append-only JSONL audit log
  → Evidence manifest JSON with cross-references
```

The screenshot is the **evidentiary anchor**. When machine-readable HTML disagrees with what the user visually sees, the screenshot wins.

---

## Statistical Capabilities

- **Mann-Whitney U** (non-parametric, two-sided) — primary test
- **Welch's t-test** (parametric)
- **Kruskal-Wallis H** (3+ country non-parametric)
- **One-way ANOVA** (3+ country parametric)
- **Shapiro-Wilk normality gate** (minimum n=8)
- **Three price lenses**: displayed, gross-estimate, base-rate

All tests gated on **condition equivalence**: cancellation policy, breakfast inclusion, and tax/fee disclosure must match across countries before price deltas are directly comparable.

---

## Example: Grand Luxe Singapore ×10

30 captures across SG/US, 30/30 clean, repeated sampling in a bounded window:

| Country | Displayed Price (USD) | Std Dev | Samples |
|---------|----------------------|---------|---------|
| Singapore | $5,671.36 | 0.00 | 10/10 |
| United States | $5,220.00 | 0.00 | 10/10 |

**Mann-Whitney U p-value: 1.59×10⁻⁵** — statistically significant disparity. SG users see prices 8.65% higher for the identical hotel room on the same dates.

See `examples/` for the full evidence manifest and report.

---

## Quickstart

### Prerequisites
- Python 3.10+
- Playwright browsers: `playwright install chromium`
- Bright Data API key (or proxy credentials)

### Install
```bash
git clone https://github.com/YOUR_USERNAME/shadowbuyer.git
cd shadowbuyer
pip install -e .
```

### Configure
```bash
cp .env.example .env
# Edit .env with your Bright Data credentials:
#   BRIGHTDATA_API_KEY=...
#   or BRIGHTDATA_USERNAME + BRIGHTDATA_PASSWORD
```

### Run
```bash
# Quick smoke test (US only, 1 sample)
python -m shadowbuyer.main --smoke-test

# Full multi-country audit
python -m shadowbuyer.main \
  --countries US,SG,GB \
  --repetitions 10 \
  --target-url "https://www.booking.com/hotel/sg/example.html"
```

### Run Tests
```bash
pytest tests/ -v
```

---

## Hackathon Tracks

**Primary: Track 1 — UNLOCKED AGENT**
Multi-agent system that browses, extracts, reasons, and synthesizes across live websites in real time, maintaining reliable performance despite geo-blocks and dynamic content.

**Secondary: Track 2 — UNLOCKED INTELLIGENCE**
Always-on web data pipeline producing structured, AI-ready audit evidence with continuous statistical monitoring.

---

## Project Structure

```
shadowbuyer/
├── src/shadowbuyer/
│   ├── agents/         # Coordinator, Worker, ExtractionReviewer, AuditReviewer
│   ├── models/         # Pydantic data contracts (experiment, capture, extraction, report)
│   ├── net/            # Bright Data Unlocker client, Playwright renderer, diagnostics
│   ├── stats/          # Statistical tests, FX normalization
│   ├── storage/        # Tamper-evident evidence persistence
│   ├── graph/          # Neo4j lineage ingestion
│   └── rag/            # DOM chunking, LLM extraction, retrieval
├── tests/              # 66 pytest tests
├── tools/              # Utility scripts (proxy heartbeat, stats simulator, evidence auditor)
├── scripts/            # Batch audit scripts
├── demo/               # Demo materials (executive summary, sample audit report)
└── examples/           # Example experiment data
```

---

## License

MIT
