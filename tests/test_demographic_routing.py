"""ZIP-level demographic audit routing tests."""

from __future__ import annotations

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.coordinator import _analysis_group_keys
from shadowbuyer.main import _parse_geo_targets, build_parser
from shadowbuyer.models.experiment import ExperimentConfig, FingerprintProfile, GeoTarget
from shadowbuyer.models.extraction import ExtractionResult


def test_parse_us_zip_targets_creates_distinct_geo_targets() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "--us-zip-targets",
            "94027:atherton_high_income,90011:los_angeles_low_income,95834:sacramento_control",
        ]
    )

    targets = _parse_geo_targets(args)

    assert [target.postal_code for target in targets] == ["94027", "90011", "95834"]
    assert [target.audit_group_key for target in targets] == [
        "US_94027_atherton_high_income",
        "US_90011_los_angeles_low_income",
        "US_95834_sacramento_control",
    ]


def test_analysis_group_keys_split_one_country_by_zip() -> None:
    config = ExperimentConfig(
        experiment_id="income-demo",
        target_url_template="https://example.com/hotel",
        countries=["US"],
        geo_targets=[
            GeoTarget(
                country="US",
                postal_code="94027",
                region_label="atherton_high_income",
                audit_group_key="US_94027_atherton_high_income",
            ),
            GeoTarget(
                country="US",
                postal_code="90011",
                region_label="los_angeles_low_income",
                audit_group_key="US_90011_los_angeles_low_income",
            ),
            GeoTarget(
                country="US",
                postal_code="95834",
                region_label="sacramento_control",
                audit_group_key="US_95834_sacramento_control",
            ),
        ],
        repetitions_per_country=1,
        sampling_window_seconds=30,
        fingerprint_profile=FingerprintProfile(
            user_agent="DemographicTest/1.0",
            accept_language="en-US",
        ),
    )

    assert _analysis_group_keys(config) == [
        "US_94027_atherton_high_income",
        "US_90011_los_angeles_low_income",
        "US_95834_sacramento_control",
    ]


def test_audit_reviewer_aggregates_by_audit_group_key() -> None:
    reviewer = AuditReviewer("audit-zip", min_samples_per_country=1)
    observations = [
        _extraction("US_94027_atherton_high_income", 5100.0),
        _extraction("US_90011_los_angeles_low_income", 5200.0),
        _extraction("US_95834_sacramento_control", 5150.0),
    ]

    report = __import__("asyncio").run(
        reviewer.run(
            observations,
            "income-demo",
            [
                "US_94027_atherton_high_income",
                "US_90011_los_angeles_low_income",
                "US_95834_sacramento_control",
            ],
        )
    )

    assert [aggregate.country for aggregate in report.aggregates] == [
        "US_94027_atherton_high_income",
        "US_90011_los_angeles_low_income",
        "US_95834_sacramento_control",
    ]


def _extraction(group_key: str, price: float) -> ExtractionResult:
    return ExtractionResult(
        extraction_id=f"ext-{group_key}",
        capture_id=f"cap-{group_key}",
        experiment_id="income-demo",
        proxy_country="US",
        target_postal_code=group_key.split("_", 2)[1],
        audit_group_key=group_key,
        sample_index=0,
        raw_currency="USD",
        raw_price=price,
        normalized_usd_price=price,
        gross_price_usd_estimate=price + 100,
        base_price_usd_estimate=price - 100,
        source_hash="a" * 64,
        source_hash_kind="dom_composite_sha256",
    )
