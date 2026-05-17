"""Bright Data proxy heartbeat probe.

This tool verifies the physical outbound path before any Booking capture work.
It intentionally uses requests with trust_env=False so local environment proxy
variables cannot silently contaminate the result.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import quote, urlparse, urlunparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from shadowbuyer.config import get_settings


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""

    parser = argparse.ArgumentParser(description="Probe Bright Data proxy egress.")
    parser.add_argument(
        "--region",
        required=True,
        help="Target proxy region, e.g. sg or us-ny.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Request timeout in seconds.",
    )
    return parser.parse_args()


def region_username(base_username: str, region: str) -> str:
    """Append Bright Data region hints to a configured proxy username."""

    clean_region = region.strip().lower()
    if not clean_region:
        raise ValueError("--region must not be empty")

    parts = clean_region.split("-")
    country = parts[0]
    suffix = f"-country-{country}"
    if len(parts) >= 2:
        # For inputs like us-ny, treat the second part as a state/region code.
        suffix += f"-state-{parts[1]}"
    return f"{base_username}{suffix}"


def proxy_url_for_region(region: str) -> str:
    """Build an authenticated Bright Data SuperProxy URL for a region."""

    settings = get_settings()
    parsed = urlparse(settings.brightdata_superproxy_url)
    scheme = parsed.scheme or "http"
    hostname = parsed.hostname or settings.brightdata_host
    port = parsed.port or settings.brightdata_port

    username = parsed.username or settings.brightdata_username
    password = parsed.password or settings.brightdata_password
    if not username or not password:
        raise RuntimeError(
            "Bright Data proxy username/password are required. Set "
            "BRIGHTDATA_USERNAME and BRIGHTDATA_PASSWORD or provide credentials "
            "inside BRIGHTDATA_SUPERPROXY_URL."
        )

    region_user = region_username(username, region)
    auth = f"{quote(region_user, safe='')}:{quote(password, safe='')}"
    netloc = f"{auth}@{hostname}:{port}"
    return urlunparse((scheme, netloc, "", "", "", ""))


def main() -> None:
    """Run the proxy heartbeat request and print egress metadata."""

    try:
        import requests
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency: requests. Install it before running proxy_heartbeat.py."
        ) from exc

    args = parse_args()
    proxy_url = proxy_url_for_region(args.region)
    proxies = {"http": proxy_url, "https": proxy_url}

    session = requests.Session()
    session.trust_env = False
    response = session.get(
        "https://lumtest.com/myip.json",
        proxies=proxies,
        timeout=args.timeout,
    )
    response.raise_for_status()
    payload = response.json()

    print("Bright Data proxy heartbeat OK")
    print(f"region: {args.region}")
    print(f"ip: {payload.get('ip')}")
    print(f"country: {payload.get('country')}")
    print(f"asn: {payload.get('asn') or payload.get('asnum')}")
    print("raw:")
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
