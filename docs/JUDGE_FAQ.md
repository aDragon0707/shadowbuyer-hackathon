# ShadowBuyer Judge FAQ

## What is ShadowBuyer?

ShadowBuyer is a Bright Data-powered Booking market transparency evidence agent.
It turns country-targeted public web access into replayable evidence packages:
raw HTML, rendered screenshots, SHA-256 hashes, extraction provenance,
manifests, reports, and claim boundaries.

## Is this just a Booking scraper?

No. A scraper returns rows. ShadowBuyer returns an audit package. Each sample
preserves what was fetched, what was rendered, which hashes bind the artifacts,
whether the geo preflight matched, and whether the sample is clean enough to
support a claim.

## Where is Bright Data used?

Bright Data is the sensing layer:

- Web Unlocker REST path for live public web access
- country-targeted exit routing
- geo preflight before Booking capture
- a live four-country expansion proof across US, SG, GB, and DE

## What is the strongest evidence in the demo?

The stable replay package is the main evidence:

- SG/US
- `20/20` clean captures
- repeated sampling
- target-block crops
- price / fee / condition lenses
- condition gate blocking on tax/fee inclusion versus exclusion

## What does the four-country live probe prove?

It proves the live Bright Data path and evidence chain can fan out across four
markets in this repo:

- experiment: `audit-20260526T095232Z`
- countries: US, SG, GB, DE
- one sample per country
- `4/4` geo preflight passed
- `4/4` clean HTML + screenshot captures
- HTML, screenshot, structural, and price-integrity hashes were present

It is a single-sample live expansion proof, not a statistical conclusion.

## Why not claim discrimination?

Because ShadowBuyer is an evidence system, not a court. It reports bounded
consumer-facing transparency signals and methodology notes. It does not claim
legal discrimination, illegality, platform-wide findings, or guaranteed
real-time access.

## What is the business value?

Hotel revenue teams can audit how OTA partners display the same public offer
across markets: price, taxes, fees, promotion labels, cancellation terms,
breakfast, payment conditions, and inventory signals. Regulators and policy
teams can inspect public fee-transparency patterns without relying on
unverifiable screenshots or disposable scrape rows.

## What should judges run?

Use the replay-first runner:

```powershell
python scripts\demo_all.py
```

Optional live proof:

```powershell
python scripts\demo_all.py --include-live
```

The optional live path uses `scripts\run_live_audit.py`, which pins this
repository's `src` directory first to avoid importing another local checkout.
