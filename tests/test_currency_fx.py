"""Currency-native sampling and FX normalization tests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.main import _default_target_url
from shadowbuyer.models.capture import CaptureStatus, RawCapture
from shadowbuyer.models.extraction import ExtractionResult
from shadowbuyer.net.url_policy import forced_currency_params, strip_forced_currency_params
from shadowbuyer.stats.fx import (
    EUR_TO_USD_RATE,
    GBP_TO_USD_RATE,
    SGD_TO_USD_RATE,
    normalize_price_to_usd,
)
from shadowbuyer.storage.evidence import sha256_bytes


def test_url_policy_strips_forced_currency_params() -> None:
    url = (
        "https://www.booking.com/searchresults.html"
        "?ss=Paris&selected_currency=USD&currency=USD&group_adults=2"
    )

    scrubbed = strip_forced_currency_params(url)

    assert forced_currency_params(scrubbed) == []
    assert "group_adults=2" in scrubbed
    assert "selected_currency" not in scrubbed
    assert "currency=USD" not in scrubbed


def test_default_target_url_is_currency_native() -> None:
    assert forced_currency_params(_default_target_url()) == []


def test_static_fx_normalizes_sgd_to_usd() -> None:
    assert normalize_price_to_usd("SGD", 100.0) == pytest.approx(
        100.0 * SGD_TO_USD_RATE
    )
    assert normalize_price_to_usd("USD", 100.0) == pytest.approx(100.0)


def test_static_fx_normalizes_gbp_and_eur_to_usd() -> None:
    assert normalize_price_to_usd("£", 100.0) == pytest.approx(
        100.0 * GBP_TO_USD_RATE
    )
    assert normalize_price_to_usd("GBP", 100.0) == pytest.approx(
        100.0 * GBP_TO_USD_RATE
    )
    assert normalize_price_to_usd("€", 100.0) == pytest.approx(
        100.0 * EUR_TO_USD_RATE
    )


def test_extraction_result_carries_raw_and_normalized_price(
    tmp_path: Path,
) -> None:
    asyncio.run(_extraction_result_carries_raw_and_normalized_price(tmp_path))


async def _extraction_result_carries_raw_and_normalized_price(tmp_path: Path) -> None:
    html = (
        b'<html><body><span data-testid="price-and-discounted-price">'
        b"S$ 1,000</span></body></html>"
    )
    screenshot = tmp_path / "screen.png"
    screenshot.write_bytes(b"screen")
    capture = RawCapture(
        capture_id="cap-sg-0",
        task_id="task-sg-0",
        experiment_id="exp-fx",
        country="SG",
        sample_index=0,
        target_url="https://www.booking.com/searchresults.html?ss=Paris",
        html_bytes=html,
        html_sha256=sha256_bytes(html),
        screenshot_path=screenshot,
        screenshot_sha256=sha256_bytes(b"screen"),
        headers_sent={"User-Agent": "FxTest/1.0"},
        trace_id="trace-fx",
        fetched_at=datetime.now(timezone.utc),
        response_time_ms=10,
        status=CaptureStatus.SUCCESS,
        http_status_code=200,
    )

    result = await ExtractionReviewer("extract-fx").extract(capture)

    assert result.currency == "S$"
    assert result.raw_currency == "SGD"
    assert result.raw_price == pytest.approx(1000.0)
    assert result.normalized_usd_price == pytest.approx(1000.0 * SGD_TO_USD_RATE)
    assert result.extracted_data is not None
    assert result.extracted_data.price.normalized_usd_price == pytest.approx(
        1000.0 * SGD_TO_USD_RATE
    )


def test_audit_reviewer_uses_normalized_usd_prices() -> None:
    asyncio.run(_audit_reviewer_uses_normalized_usd_prices())


async def _audit_reviewer_uses_normalized_usd_prices() -> None:
    observations = [
        _extraction("SG", index, raw=1000.0, normalized=740.0)
        for index in range(5)
    ] + [
        _extraction("US", index, raw=700.0, normalized=700.0)
        for index in range(5)
    ]

    report = await AuditReviewer("audit-fx").run(observations, "exp-fx", ["SG", "US"])

    by_country = {aggregate.country: aggregate for aggregate in report.aggregates}
    assert by_country["SG"].price_amounts == [740.0] * 5
    assert by_country["US"].price_amounts == [700.0] * 5
    assert report.pairwise_differences[0].mean_difference == pytest.approx(-40.0)
    assert "normalized_usd_price" in report.stat_tests[0].note


def _extraction(
    country: str,
    sample_index: int,
    *,
    raw: float,
    normalized: float,
) -> ExtractionResult:
    return ExtractionResult(
        extraction_id=f"x-{country}-{sample_index}",
        capture_id=f"c-{country}-{sample_index}",
        experiment_id="exp-fx",
        proxy_country=country,
        sample_index=sample_index,
        price_value=raw,
        currency="S$" if country == "SG" else "$",
        raw_currency="SGD" if country == "SG" else "USD",
        raw_price=raw,
        normalized_usd_price=normalized,
        source_hash="a" * 64,
        source_hash_kind="html_sha256",
    )
