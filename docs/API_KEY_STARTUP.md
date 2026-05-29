# Bright Data API Key Startup

Use this after Bright Data provides API credits or credentials.

Current D-Day note:

- Bright Data API key has been received.
- Account/API access was locally validated without printing secrets.
- Web Unlocker REST succeeded against a Bright Data geo test endpoint.
- Do not write the API key, zone password, or full proxy username into docs,
  README, demo HTML, logs, or screenshots.

## Objective

Load credentials safely, run a minimal live smoke, and produce one fresh
Bright Data-backed evidence artifact from this repository.

## Security Rules

- Do not print API keys, proxy passwords, or full proxy usernames.
- Do not commit `.env`.
- Do not paste secrets into README, docs, demo HTML, logs, or screenshots.
- Only report whether required variables are present.

## Step 1 - Create `.env`

If credentials arrive as API key:

```powershell
Copy-Item .env.example .env
```

Then edit:

```text
BRIGHTDATA_API_KEY=...
BRIGHTDATA_ZONE=<active-unblocker-zone>
```

The API key path uses Bright Data REST requests with:

```text
Authorization: Bearer <secret>
endpoint: https://api.brightdata.com/request
zone: <active-unblocker-zone>
```

The `zone` value is required. The default placeholder `unlocker` is not enough
unless that is an actual active zone in the account.

If credentials arrive as proxy username/password:

```powershell
Copy-Item .env.example .env
```

Then edit:

```text
BRIGHTDATA_USERNAME=...
BRIGHTDATA_PASSWORD=...
BRIGHTDATA_ZONE=...
```

The proxy path is separate from the API key path. A Bright Data API key does
not automatically equal a `brd-customer-...-zone-...` proxy username/password.

If `F:\booking\.env` already contains valid credentials and the user approves
copying it:

```powershell
Copy-Item F:\booking\.env F:\shadowbuyer-hackathon\.env
```

## Step 2 - Secret-Safe Presence Check

PowerShell check:

```powershell
$vars = 'BRIGHTDATA_API_KEY','BRIGHTDATA_USERNAME','BRIGHTDATA_PASSWORD','BRIGHTDATA_ZONE','BRD_API_KEY','BRD_TOKEN','BRD_USER','BRD_PASS','BRD_ZONE'
foreach ($name in $vars) {
  $value = [Environment]::GetEnvironmentVariable($name)
  [PSCustomObject]@{
    Name = $name
    Present = -not [string]::IsNullOrEmpty($value)
    Length = if ($value) { $value.Length } else { 0 }
  }
}
```

Do not print actual values.

## Step 2.5 - Account Readiness Check

Use Bright Data console or account API to confirm:

- at least one active unblocker zone exists
- the selected zone supports Web Unlocker REST
- the selected zone supports country targeting needed for the audit

Record only the result, not secrets.

## Step 3 - Run Tests Before Live Call

```bash
python -m pytest -q
python -m compileall -q src scripts tools
```

Expected current result:

```text
101 passed, 2 warnings
```

## Step 4 - Run Offline Replay

```bash
python scripts/replay_demo.py
```

This confirms the demo fallback before spending any Bright Data credits.

## Step 5 - First Live Smoke

Run the smallest useful live check:

Use the repo-local wrapper so this checkout's `src` package is imported first.

```powershell
python scripts\run_live_audit.py --smoke-test --countries US --repetitions 1 --disable-neo4j
```

Success criteria:

- no credential error
- geo preflight runs
- capture result or preserved dirty result is written
- local `artifacts/` receives the run
- output includes manifest/report path if the pipeline reaches report stage

## Step 6 - Inspect Artifacts

Look under:

```text
F:\shadowbuyer-hackathon\artifacts\runs
```

Check for:

- run directory
- country subdirectory
- `.html`
- `.png`
- `.raw_capture.json` or `.capture_result.json`
- `evidence_manifest_*.json`
- `report_*.json`

## Step 7 - Decide Live vs Replay Demo

Use live demo if:

- US-only smoke passes
- output writes locally
- command finishes in a predictable time
- screenshots are present or failures are well preserved

Use replay demo if:

- Bright Data key is delayed
- Booking blocks or changes
- live command is too slow
- screenshots fail during recording

## Step 8 - Optional Small Multi-Country Run

Only after US-only smoke passes:

```powershell
python scripts\run_live_audit.py `
  --countries US,SG `
  --repetitions 2 `
  --target-room-title "Grand Luxe Family Queen Room with Sofa Bed" `
  --target-url "https://www.booking.com/hotel/us/the-plaza.en-gb.html" `
  --disable-neo4j
```

Do not jump straight to x10 during demo prep.

## Common Failures

### Missing credentials

Symptom:

```text
Bright Data credentials are required in .env
```

Fix:

- create `.env`
- set API key or proxy credentials
- restart shell if env vars were exported outside `.env`

### Geo preflight mismatch

Symptom:

```text
Regional network preflight failed
```

Fix:

- verify zone supports country targeting
- verify username token does not hard-code another country
- try US-only first

### Rendering failure

Symptom:

- HTML exists
- screenshot missing or unverified

Fix:

- keep the dirty sample
- do not label it clean
- use replay path for recording

### Long run time

Fix:

- reduce countries to US
- reduce repetitions to 1
- increase timeout only after confirming credentials work

## Success Receipt Template

After the first successful live smoke, record:

```text
Live smoke date:
Command:
Experiment ID:
Countries:
Manifest path:
Report path:
Clean captures:
Dirty captures:
Geo preflight:
Screenshot status:
Notes:
```
