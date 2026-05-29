# ShadowBuyer Submission Assets

This file tracks the official hackathon submission package.

## Official Fields

### Project Title

ShadowBuyer

### Short Description

Bright Data-powered Booking market transparency evidence agent.

### Long Description

ShadowBuyer is a multi-agent web data audit system for live Booking / hotel
market transparency. A coordinator defines a controlled experiment, Bright
Data-backed workers collect country-targeted public-page evidence, and reviewer
agents extract, compare, and report bounded findings.

Unlike a generic scraper, ShadowBuyer preserves raw HTML, rendered screenshots,
target-offer crops, SHA-256 hashes, append-only audit logs, manifests, and
statistical reports. The source system already supports multiple Booking offer
lenses: displayed price, taxes and fees, inventory / availability, promotions
and Genius-style deals, cancellation, breakfast, and payment conditions. The
hackathon demo focuses on price and fee transparency as the clearest Bright Data
travel wedge.

The system is designed for hotel revenue teams auditing OTA display parity and
for regulators or policy teams reviewing public fee-transparency patterns.

The product does not claim legal discrimination. It reports bounded
consumer-facing transparency evidence with explicit methodology notes.

### Technology & Category Tags

Suggested tags:

- Bright Data
- AI Agents
- Web Data
- Web Unlocker
- Proxies
- Playwright
- Python
- Asyncio
- Evidence Chain
- Hotel Tech
- RegTech
- Compliance
- Data Infrastructure
- Statistical Audit
- Travel Intelligence
- Fee Transparency

### Track Mapping

Primary:

- Track 1: UNLOCKED - AGENT

Secondary:

- Track 2: UNLOCKED - INTELLIGENCE
- Track 3: UNLOCKED - INFRASTRUCTURE

Reason:

- official rules allow one submission to span multiple tracks
- ShadowBuyer is an agent workflow, an intelligence package, and a web data
  infrastructure layer

### Demo Application Platform

Ready for local static demo. Hosting is pending GitHub Pages or Netlify.

Options:

- GitHub Pages
- Netlify
- local static HTML shown in video

### Application URL

Pending hosted URL.

Recommended:

```text
https://<github-user>.github.io/shadowbuyer-hackathon/
```

or Netlify equivalent.

### Public GitHub Repository

Pending user approval to publish.

### Cover Image

Ready:

```text
demo/shadowbuyer-cover.png
```

Source:

```text
demo/cover.html
```

Suggested text:

```text
ShadowBuyer
Live Web Audit Agent
Hotel pricing + regulatory transparency
Powered by Bright Data
```

Suggested visual:

- split between hotel booking page and evidence manifest
- Bright Data access layer in the middle
- clean, enterprise, not dark cyberpunk

### Video Presentation

Script ready:

```text
docs/VIDEO_SCRIPT.md
```

Target length:

```text
2-3 minutes
```

Flow:

1. problem
2. Bright Data role
3. agent architecture
4. replay/live evidence layers
5. hotel + regulator business value

Demo command:

```text
python scripts\demo_all.py
```

Optional live proof:

```text
python scripts\demo_all.py --include-live
```

### Slide Presentation

Ready:

```text
demo/ShadowBuyer_Hackathon_Deck.pptx
```

Source copy:

```text
docs/SLIDE_DECK_OUTLINE.md
```

Suggested 6 slides:

1. The problem: live web data is not evidence
2. ShadowBuyer: multi-agent audit system
3. Bright Data: country-targeted public web access
4. Evidence package: HTML + screenshot + SHA-256, manifest, report
5. Business value: hotels + regulators
6. Demo, status, next steps

## Judging Criteria Copy

### Application of Technology

ShadowBuyer uses Bright Data as the sensing layer for country-targeted public
web access. It combines a multi-agent Python pipeline, Playwright rendering,
visual evidence capture, SHA-256 artifact verification, structural DOM hashing,
statistical review, and offline replay.

### Presentation

The demo shows a clear path from public web page to evidence package: replay or
live smoke, manifest, report, and business interpretation. The story is hotel
pricing transparency plus regulatory fee-transparency review.

### Business Value

Hotel revenue teams can use ShadowBuyer to audit how OTA partners display
rooms, inventory, taxes, fees, promotions, and conditions across markets.
Regulators and policy teams can use the same evidence framework to inspect
consumer-facing transparency patterns without overclaiming legal conclusions.

### Originality

ShadowBuyer is not a price scraper. It is an evidence infrastructure layer for
AI agents: live web access, visual proof, tamper-evident artifacts, statistical
review, and a claim boundary.

## Submission Checklist

| Asset | Status | Owner |
| --- | --- | --- |
| Project title | Ready | Codex |
| Short description | Drafted | Codex |
| Long description | Drafted | Codex |
| Tags | Drafted | Codex |
| Track mapping | Ready | Codex |
| Cover image | Ready | Codex |
| Video script | Ready | Codex |
| Slides | Ready | Codex |
| Judge FAQ | Ready | `docs/JUDGE_FAQ.md` |
| One-command demo runner | Ready | `scripts/demo_all.py` |
| Public GitHub repo | Pending D-Day decision | User + Codex |
| Application URL | Pending | Codex |
| Live Bright Data smoke | Done: geo preflight passed, capture preserved as a dirty / timeout / blocked / geo-mismatched sample rather than clean evidence | Codex |
| Replay demo | Ready | Codex |

## Do Not Submit Claims

Avoid:

- "proves discrimination"
- "litigation-ready"
- "platform-wide finding"
- "always bypasses blocking"
- "real-time guaranteed"
- "all hotels"
- "global country coverage"

Use:

- "bounded audit"
- "consumer-facing transparency evidence"
- "screenshot-backed"
- "country-targeted public-page evidence"
- "methodology notes"
- "claim boundary aware"
