# Bright Data Validation Notes

Last updated: 2026-05-26

This file records what was validated after receiving Bright Data access. It is
safe for the repository because it does not contain API keys, proxy passwords,
or full proxy usernames.

## What We Have

- Bright Data API key has been received.
- Account API access works.
- Active zones are visible through the Bright Data account API.
- Active product types detected locally:
  - unblocker zones
  - browser API zones
  - rotating proxy style zone
- Web Unlocker REST request succeeded against a Bright Data geo test endpoint.
- The response confirmed a US exit for a US-targeted request.

## What The API Key Can Do

For this project, the API key is useful for:

- calling Bright Data REST APIs with `Authorization: Bearer ...`
- listing active zones for account readiness checks
- using Web Unlocker REST requests when a valid `zone` is supplied
- proving Bright Data product integration for the hackathon

The API key alone is not the same thing as SuperProxy credentials. The proxy
path needs Bright Data username/password-style credentials if we want to use
`brd.superproxy.io:22225` directly.

## Required Local `.env` Shape

Use one of these two paths.

### Path A - REST Web Unlocker

```text
BRIGHTDATA_API_KEY=<secret>
BRIGHTDATA_ZONE=<active-unblocker-zone>
BRIGHTDATA_UNLOCKER_ENDPOINT=https://api.brightdata.com/request
```

This is the fastest route now because the received API key has already been
validated with Web Unlocker REST.

### Path B - SuperProxy

```text
BRIGHTDATA_USERNAME=brd-customer-<customer>-zone-<zone>
BRIGHTDATA_PASSWORD=<secret>
BRIGHTDATA_ZONE=<zone>
BRIGHTDATA_HOST=brd.superproxy.io
BRIGHTDATA_PORT=22225
```

Use this only if the Bright Data console provides proxy username/password
credentials for the zone.

## Safe Validation Commands

Do not print the key. Check only presence and length:

```powershell
$vars = 'BRIGHTDATA_API_KEY','BRIGHTDATA_ZONE','BRIGHTDATA_USERNAME','BRIGHTDATA_PASSWORD'
foreach ($name in $vars) {
  $value = [Environment]::GetEnvironmentVariable($name)
  [PSCustomObject]@{
    Name = $name
    Present = -not [string]::IsNullOrWhiteSpace($value)
    Length = if ($value) { $value.Length } else { 0 }
  }
}
```

## Current Recommendation

Use REST Web Unlocker first:

1. create local `.env`
2. set `BRIGHTDATA_API_KEY`
3. set `BRIGHTDATA_ZONE` to an active unblocker zone from the Bright Data
   console
4. run US-only smoke

Only switch to SuperProxy if the REST path cannot support the target page or if
the Scraping Browser path becomes necessary.
