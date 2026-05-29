# ShadowBuyer 150-Second Demo Video Script

Target length: 2 minutes 30 seconds.

## 0:00-0:18 - Hook

Show: `demo/index.html` hero.

Say:

> Most agents scrape. ShadowBuyer produces audit-grade evidence. For hotel
> pricing and fee transparency, teams need to know what a real user saw, from
> which market, with screenshots, hashes, and a reproducible trail.

## 0:18-0:45 - Bright Data Role

Show: Bright Data section.

Say:

> Bright Data is the sensing layer. ShadowBuyer uses country-targeted public
> web access, Web Unlocker, and geo preflight before it labels any sample as
> clean evidence.

## 0:45-1:15 - Two Evidence Layers

Show: Proof Layers section, then terminal:

```powershell
python scripts\demo_all.py
```

Say:

> The main evidence is a stable replay: Singapore and the United States, 20 out
> of 20 clean captures, repeated sampling, screenshots, target crops, hashes,
> and a condition gate. The live expansion proof is separate: US, Singapore,
> Great Britain, and Germany, one sample each, four out of four clean captures.
> Replay here means preserved HTML, screenshots, hashes, and extraction
> provenance from prior clean captures, not synthetic data.

Optional live rerun only if you intentionally want to spend the time:

```powershell
python scripts\demo_all.py --include-live
```

## 1:15-1:55 - Evidence Chain

Show: evidence section and example manifest/report.

Say:

> ShadowBuyer does not return only a price. It returns an audit package: raw
> HTML, rendered screenshot, target crop, SHA-256 hashes, extraction
> provenance, an append-only audit log, manifest, and report. Dirty, timeout,
> blocked, or geo-mismatched samples stay in the trail and are not relabeled as
> clean.

## 1:55-2:20 - Business Value

Show: value section.

Say:

> Hotel revenue teams can audit how OTA partners display the same room, taxes,
> fees, promotions, inventory signals, and conditions across markets.
> Regulators and policy teams can inspect public fee-transparency patterns with
> conservative methodology notes.

## 2:20-2:30 - Claim Boundary

Show: claim boundary.

Say:

> ShadowBuyer does not claim legal discrimination or platform-wide conclusions.
> It reports bounded, consumer-facing transparency evidence backed by Bright
> Data and replayable artifacts.

## Recording Checklist

- Hide `.env` and all credential screens.
- Open `demo/index.html`.
- Open terminal in `F:\shadowbuyer-hackathon`.
- Run `python scripts\demo_all.py`.
- Optionally run `python scripts\final_submission_check.py` before recording.
- Do not rerun live during the final take unless you are comfortable with
  waiting and preserving any dirty result honestly.
- Do not show full API keys, proxy usernames, or passwords.

## Should We Record Your Computer?

Yes. Record your local computer, not a remote abstraction:

1. Browser window on `demo/index.html`.
2. Terminal in `F:\shadowbuyer-hackathon`.
3. Run `python scripts\demo_all.py`.
4. Show `docs/JUDGE_FAQ.md` or the submission page only if time remains.

Use OBS, Loom, Zoom local recording, or PowerPoint screen recording. Keep the
screen at 1440p or 1080p, zoom terminal text to a readable size, and never show
`.env` or account pages.
