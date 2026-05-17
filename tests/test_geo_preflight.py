"""Geo preflight gate tests."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from shadowbuyer.main import _geo_preflight, _parse_geo_preflight_result
from shadowbuyer.models.experiment import ExperimentConfig, FingerprintProfile, GeoTarget
from shadowbuyer.net.unlocker import FetchResult
from shadowbuyer.storage.evidence import EvidenceManager


class _FakeUnlocker:
    def __init__(self, observed_by_country: dict[str, str]) -> None:
        self.observed_by_country = observed_by_country
        self.calls: list[dict[str, object]] = []

    async def fetch(
        self,
        url: str,
        canonical_headers: dict[str, str],
        country: str,
        postal_code: str | None = None,
    ) -> FetchResult:
        self.calls.append(
            {"url": url, "country": country, "postal_code": postal_code}
        )
        observed = self.observed_by_country[country]
        body = json.dumps(
            {
                "ip": f"203.0.113.{len(country)}",
                "country": observed,
                "geo": {"city": "test-city", "tz": "UTC"},
            }
        ).encode("utf-8")
        return FetchResult(200, body, {}, 12)


def _config() -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id="exp-geo",
        target_url_template="https://example.com",
        countries=["SG", "US"],
        repetitions_per_country=1,
        sampling_window_seconds=30,
        fingerprint_profile=FingerprintProfile(
            user_agent="GeoTest/1.0",
            accept_language="en-US",
        ),
    )


def test_parse_geo_preflight_result_extracts_country() -> None:
    result = FetchResult(
        200,
        b'{"ip":"203.0.113.8","country":"SG","geo":{"city":"Singapore","tz":"Asia/Singapore"}}',
        {},
        20,
    )

    record = _parse_geo_preflight_result("SG", result)

    assert record["expected_country"] == "SG"
    assert record["observed_country"] == "SG"
    assert record["city"] == "Singapore"


def test_parse_geo_preflight_result_records_postal_metadata() -> None:
    result = FetchResult(
        200,
        b'{"ip":"203.0.113.8","country":"US","zip":"94027","geo":{"city":"Atherton","tz":"America/Los_Angeles"}}',
        {},
        20,
    )

    record = _parse_geo_preflight_result(
        "US",
        result,
        expected_postal_code="94027",
        target_region="atherton_high_income",
        audit_group_key="US_94027_atherton_high_income",
    )

    assert record["expected_postal_code"] == "94027"
    assert record["observed_postal_code"] == "94027"
    assert record["audit_group_key"] == "US_94027_atherton_high_income"


def test_geo_preflight_passes_when_countries_match(tmp_path: Path) -> None:
    records = asyncio.run(
        _geo_preflight(
            _FakeUnlocker({"SG": "SG", "US": "US"}),  # type: ignore[arg-type]
            EvidenceManager(tmp_path, audit_log_path=tmp_path / "audit.jsonl"),
            _config(),
        )
    )

    assert [record["observed_country"] for record in records] == ["SG", "US"]


def test_geo_preflight_blocks_country_mismatch(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Regional network preflight failed"):
        asyncio.run(
            _geo_preflight(
                _FakeUnlocker({"SG": "US", "US": "US"}),  # type: ignore[arg-type]
                EvidenceManager(tmp_path, audit_log_path=tmp_path / "audit.jsonl"),
                _config(),
            )
        )


def test_geo_preflight_passes_zip_target_to_unlocker(tmp_path: Path) -> None:
    config = ExperimentConfig(
        experiment_id="exp-geo-zip",
        target_url_template="https://example.com",
        countries=["US"],
        geo_targets=[
            GeoTarget(
                country="US",
                postal_code="94027",
                region_label="atherton_high_income",
                audit_group_key="US_94027_atherton_high_income",
            )
        ],
        repetitions_per_country=1,
        sampling_window_seconds=30,
        fingerprint_profile=FingerprintProfile(
            user_agent="GeoTest/1.0",
            accept_language="en-US",
        ),
    )
    unlocker = _FakeUnlocker({"US": "US"})

    records = asyncio.run(
        _geo_preflight(
            unlocker,  # type: ignore[arg-type]
            EvidenceManager(tmp_path, audit_log_path=tmp_path / "audit.jsonl"),
            config,
        )
    )

    assert records[0]["expected_postal_code"] == "94027"
    assert unlocker.calls[0]["postal_code"] == "94027"
