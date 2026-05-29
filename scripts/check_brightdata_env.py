"""Secret-safe Bright Data readiness check for hackathon demos."""

from __future__ import annotations

import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"

KEYS = (
    "BRIGHTDATA_API_KEY",
    "BRIGHTDATA_ZONE",
    "BRIGHTDATA_UNLOCKER_ENDPOINT",
    "BRIGHTDATA_USERNAME",
    "BRIGHTDATA_PASSWORD",
    "BRIGHTDATA_HOST",
    "BRIGHTDATA_PORT",
)


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def _presence(name: str) -> dict[str, object]:
    value = os.environ.get(name, "")
    return {
        "name": name,
        "present": bool(value) and not _looks_like_placeholder(value),
        "length": len(value),
    }


def _looks_like_placeholder(value: str) -> bool:
    lowered = value.lower()
    return (
        "<" in value
        or ">" in value
        or "customer_id" in lowered
        or "zone_name" in lowered
    )


def main() -> None:
    _load_dotenv(ENV_PATH)
    api_key = os.environ.get("BRIGHTDATA_API_KEY", "")
    zone = os.environ.get("BRIGHTDATA_ZONE", "") or os.environ.get("BRD_ZONE", "")
    username = os.environ.get("BRIGHTDATA_USERNAME", "")
    password = os.environ.get("BRIGHTDATA_PASSWORD", "")
    endpoint = os.environ.get(
        "BRIGHTDATA_UNLOCKER_ENDPOINT",
        "https://api.brightdata.com/request",
    )

    report = {
        "env_file_present": ENV_PATH.exists(),
        "rest_unlocker_ready": bool(api_key and zone and endpoint)
        and not _looks_like_placeholder(zone),
        "superproxy_ready": bool(username and password)
        and not _looks_like_placeholder(username)
        and not _looks_like_placeholder(password),
        "zone_present": bool(zone) and not _looks_like_placeholder(zone),
        "endpoint_present": bool(endpoint),
        "variables": [_presence(key) for key in KEYS],
        "safe_note": (
            "Values are intentionally redacted. Lengths are shown only to "
            "verify local readiness without leaking secrets."
        ),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
