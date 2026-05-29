# ShadowBuyer Expansion Roadmap

## Expansion Principle

Expand from one credible hotel audit into a reusable public-web evidence
infrastructure product. Do not expand by making stronger claims than the
evidence supports.

## Direction 1 - Hotel Revenue Audit Product

### Buyer

- hotel revenue directors
- distribution teams
- hotel groups
- OTA relationship managers
- hospitality consultants

### Pain

Hotels often do not know how their rooms, taxes, conditions, and fee disclosure
appear to users in different countries. Screenshots are manual, inconsistent,
and hard to use in partner escalation.

### Product

An audit package for one hotel or hotel group:

- target property
- target room/rate
- countries or regions
- repeated samples
- rendered screenshots
- target-block crops
- price lenses
- condition equivalence gate
- executive summary
- partner escalation appendix

### First Paid Offer

```text
OTA Transparency Audit Sprint
Duration: 5 business days
Scope: 1 property, 3 regions, 1 target room/rate, bounded repeated sampling
Output: evidence package, executive memo, visual appendix, claim-boundary notes
```

## Direction 2 - Regulator / NGO Transparency Monitor

### User

- consumer protection agency
- policy research lab
- think tank
- journalist or public-interest group

### Pain

Regulatory teams need repeatable evidence of how public platforms disclose
taxes, fees, and conditions across regions. They need conservative wording,
not unsupported legal claims.

### Product

A periodic transparency monitor:

- selected public platforms
- selected countries
- repeated sample windows
- fee disclosure classification
- screenshots and manifests
- non-legal methodology memo
- public-report-ready visuals

### First Pilot

```text
Cross-Market Fee Transparency Monitor
Scope: 1 platform, 3 countries, 3 target properties, 2 time windows
Output: transparency asymmetry memo, screenshots, raw evidence manifest
```

## Direction 3 - Finance / Due-Diligence Intelligence

### User

- alternative data teams
- regulatory-risk analysts
- private equity hospitality diligence
- public-market OTA analysts

### Pain

Investors and diligence teams need evidence of platform behavior, regulatory
exposure, and market-specific disclosure risk. They cannot use unverified
scrapes as a diligence artifact.

### Product

An evidence-backed web data due-diligence package:

- monitored platform
- market/regulatory segmentation
- repeatable audit scripts
- artifact hashes
- derived findings with caveats
- lineage-ready JSON

### Boundary

This is not investment advice. It is a public-web transparency evidence layer
for analysts to review.

## Direction 4 - Web Data Infrastructure Toolkit

### User

- AI agent builders
- data teams
- scraping infrastructure teams
- compliance data pipelines

### Pain

Many live-web agents fail in the same places: bot blocks, geo mismatch, flaky
rendering, missing visual proof, and no reproducible artifact chain.

### Product

Reusable infrastructure components:

- Bright Data routing adapter
- geo preflight gate
- screenshot + HTML paired capture
- append-only audit logs
- target-block visual QA
- structural DOM hashing
- replay bundle

### Hackathon Value

This direction supports Track 3: UNLOCKED - INFRASTRUCTURE.

## Direction 5 - Category Expansion Beyond Hotels

Do not expand until the hotel demo is stable. Later categories:

- airline ancillary fees
- ticketing fees
- subscription checkout pricing
- marketplace seller offers
- grocery delivery fees
- insurance quote disclosures

Selection rule:

```text
Only audit public pages where screenshot + HTML + repeated sampling can
credibly capture consumer-facing differences.
```

## 30-Day Roadmap

### Week 1

- finish hackathon submission
- run fresh Bright Data smoke
- record demo video
- publish GitHub repository

### Week 2

- build judge-facing static dashboard
- add one-command demo runner
- add secret-safe Bright Data credential checker
- run one additional live property smoke if stable

### Week 3

- create hotel audit sprint sample deliverable
- create regulator memo sample deliverable
- write outreach copy for hotel revenue teams

### Week 4

- run 2-3 discovery calls
- turn feedback into one paid pilot offer
- define sample-size and evidence-cost budget for production audits

## Do Not Do Yet

- Do not build a huge SaaS dashboard before one clear buyer responds.
- Do not run broad multi-platform scraping before the hotel story is stable.
- Do not make legal claims.
- Do not add complex agent orchestration until live smoke and replay are strong.
- Do not burn Bright Data credits on exploratory x10 runs before a small smoke passes.
