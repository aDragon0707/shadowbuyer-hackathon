# ShadowBuyer Hackathon Strategy

## One-line pitch

ShadowBuyer is an AI agent that audits live Booking / travel-market offers
across countries and produces screenshot-backed, tamper-evident evidence instead
of fragile scraped rows.

## What makes it compelling

1. **Bright Data is not an add-on.**
   Country routing, unblocking, geo preflight, retry metadata, and dynamic page
   rendering are the system's core sensing layer.

2. **It solves an enterprise-grade pain.**
   Hotels, brands, agencies, funds, and policy researchers need defensible
   proof of what users saw in different markets.

3. **It avoids the usual scraper weakness.**
   The output is not just CSV. It is HTML, screenshots, target crops, hashes,
   manifests, audit logs, extraction records, and statistical review.

4. **It is broader than price comparison.**
   The source system already covers price, taxes/fees, availability/inventory,
   promotion/Genius signals, cancellation, breakfast, payment conditions, and
   same-offer condition gates.

5. **It has a sharp claim boundary.**
   The product reports transparency asymmetry and consumer-facing differences,
   not legal conclusions.

## Recommended track framing

Official page:

<https://lablab.ai/ai-hackathons/brightdata-ai-agents-web-data-hackathon>

The official challenge allows a single submission to span multiple tracks and
requires demonstrable use of at least one Bright Data product. ShadowBuyer
should be submitted as a cross-track project, with Track 1 as the headline.

**Primary track: UNLOCKED - AGENT**

Use this framing in the submission:

> ShadowBuyer is a multi-agent live-web audit system. A coordinator creates a
> controlled experiment, Bright Data-backed workers collect geo-targeted public
> page evidence, and reviewer agents extract, compare, and explain the result
> with statistical and visual provenance.

**Secondary track: UNLOCKED - INTELLIGENCE**

Use this as the data/product angle:

> Each run becomes an AI-ready evidence package: raw artifacts, structural DOM
> hashes, extraction provenance, statistical summaries, and graph-lineage hooks.

**Secondary track: UNLOCKED - INFRASTRUCTURE**

Use this as the reliability angle:

> ShadowBuyer turns brittle scraping into resilient web-data infrastructure:
> geo preflight, retry attempt preservation, screenshot verification,
> append-only audit logs, structural hashes, and offline replay packages.

## Official judging criteria mapping

| Criterion | ShadowBuyer answer |
| --- | --- |
| Application of Technology | Bright Data-backed country routing, capture/review agents, visual evidence, hashes, statistical review |
| Presentation | Replay CLI, status page, planned demo page, hotel + regulator storyline |
| Business Value | Hotels can audit OTA display parity; regulators can inspect fee-transparency and travel-market transparency patterns |
| Originality | Evidence package generator, not a generic scraper or simple price tracker |

## Required submission assets

- Project Title
- Short Description
- Long Description
- Technology & Category Tags
- Cover Image
- Video Presentation
- Slide Presentation
- Public GitHub Repository
- Demo Application Platform
- Application URL

## Demo script

### 0:00-0:30 Problem

AI agents can browse the web, but they usually cannot prove what they saw.
For commerce audits, that is fatal: geography, JavaScript, fees, and dynamic
content can change the visible offer.

### 0:30-1:20 Agent architecture

Show the 1-3-1 topology:

- Coordinator controls fingerprint, timing window, country targets
- Workers use Bright Data routing and preserve HTML + screenshot
- Reviewers extract price, tax/fee, promotion, inventory, and condition lenses,
  then run statistical and claim-boundary gates

### 1:20-2:30 Evidence chain

Open a sample manifest and point to:

- `captures[].html_sha256`
- `captures[].screenshot_sha256`
- `captures[].target_block_screenshot_sha256`
- `observations[].price_integrity_hash`
- dirty/failed sample preservation

### 2:30-3:40 Result

Show a bounded same-offer audit result:

- displayed price lens
- gross-estimate lens
- condition-equivalence caveat
- Mann-Whitney where sample gates pass
- no legal overclaim

### 3:40-4:30 Bright Data value

Emphasize that without Bright Data the system cannot credibly control:

- country exit
- public-page unblocking
- repeated sampling reliability
- dynamic public-page access

### 4:30-5:00 Business wedge

Close with three concrete customers:

- hotel revenue teams auditing OTA display parity
- consumer-protection or policy groups auditing fee transparency
- enterprise AI/data teams validating live web data quality

## Highest-leverage improvements before submission

### P0 - Load Bright Data credentials

Current state:

- Bright Data API key has been received.
- Account/API access was locally validated without printing secrets.
- Active Bright Data zones were discovered locally.
- A Web Unlocker REST geo test succeeded through an unblocker zone.
- `F:\shadowbuyer-hackathon\.env` exists locally and is ignored by git.
- US live smoke passed geo preflight; Booking capture timed out and was
  preserved as dirty/unverified evidence.

Action:

Keep the live smoke as Bright Data proof and use replay for the full clean
evidence package unless a stronger clean live target is added.

### P0 - Run a fresh live smoke from this repo

Recommended first run:

```bash
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

Pass criteria:

- geo preflight passes
- capture metadata persists
- artifacts write under local `artifacts/`
- report/manifest paths are generated

### P0 - Make the demo replayable

Done:

```bash
python scripts/replay_demo.py
```

This loads `examples/` and renders a human-readable audit summary without
Bright Data credentials. Judges can understand the system even if live Booking
access is unstable.

### P0 - Add a short video

Record a 2-3 minute flow:

1. Run tests.
2. Show `.env.example` Bright Data settings.
3. Run or replay an audit.
4. Open manifest/report.
5. Show demo PDF.

### P1 - Add a landing demo page

Use the existing demo artifacts to create a single `demo/index.html` entry
point with:

- problem
- architecture
- Bright Data integration
- evidence chain
- example finding
- claim boundaries

### P1 - Add a replay CLI

Done:

```bash
python scripts/replay_demo.py
```

It should print:

- countries
- clean/dirty captures
- available screenshots and target crops
- extracted price lenses
- statistical labels
- integrity status

### P2 - Add current hackathon submission answers

Prepare these fields:

- project name
- one-liner
- problem
- solution
- Bright Data products used
- AI agent behavior
- technical architecture
- demo link
- repo link
- business potential
- limitations and ethics

## Judge Q&A

**Q: Is this just scraping Booking?**

No. The core product is a repeatable audit agent with evidence integrity:
country routing, visual capture, hashes, manifests, extraction provenance, and
statistical review. It also tracks offer-level signals beyond price, including
tax/fee inclusion, inventory, promotions, cancellation, breakfast, and payment
conditions.

**Q: Why Bright Data?**

Bright Data provides the controlled public-web access layer: country-targeted
routing, unblocking, and reliable repeated collection. Without it, the agent
cannot distinguish real regional treatment from local network artifacts.

**Q: Are you claiming discrimination?**

No. ShadowBuyer reports bounded consumer-facing transparency and price-display
differences. Legal interpretation is outside the system.

**Q: What if samples fail?**

Failed, blocked, dirty, or geo-mismatched samples stay in the manifest with
status. They are not silently dropped or relabeled as clean.

**Q: What is the business use case?**

Compliance and revenue teams need defensible evidence of how public offers
appear across markets. ShadowBuyer converts live web pages into audit packages.

## Suggested submission copy

ShadowBuyer is a Bright Data-powered AI audit agent for live travel-market
transparency. It runs controlled cross-country experiments against public
Booking / hotel pages, captures raw HTML and rendered screenshots together,
hashes all artifacts, extracts price, tax/fee, promotion, inventory, and
condition lenses, and produces claim-bounded statistical reports. Instead of
returning fragile scraped rows, ShadowBuyer returns evidence packages that
enterprise teams can inspect, replay, and defend.
