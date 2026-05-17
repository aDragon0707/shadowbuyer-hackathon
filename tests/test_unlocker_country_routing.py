"""Bright Data routing contract tests."""

from __future__ import annotations

from shadowbuyer.net.unlocker import (
    UnlockerClient,
    _extract_zone_from_username,
    _format_country_token,
    _resolve_zone,
    _with_country_targeting,
    _with_zip_targeting,
)


def test_proxy_username_gets_country_targeting_when_missing() -> None:
    username = "brd-customer-test-zone-amazonunlocker"

    assert _with_country_targeting(username, "SG") == (
        "brd-customer-test-zone-amazonunlocker-country-sg"
    )


def test_proxy_username_placeholder_is_replaced_before_country_check() -> None:
    username = "brd-customer-test-zone-amazonunlocker-country-{country_lower}"

    formatted = _format_country_token(username, "SG")

    assert formatted == "brd-customer-test-zone-amazonunlocker-country-sg"
    assert _with_country_targeting(formatted, "SG") == formatted


def test_proxy_username_does_not_duplicate_country_targeting() -> None:
    username = "brd-customer-test-zone-amazonunlocker-country-us"

    assert _with_country_targeting(username, "SG") == username


def test_zone_can_be_extracted_from_proxy_username() -> None:
    username = "brd-customer-test-zone-amazonunlocker-country-us"

    assert _extract_zone_from_username(username) == "amazonunlocker"


def test_default_unlocker_zone_yields_to_username_zone() -> None:
    username = "brd-customer-test-zone-amazonunlocker"

    assert _resolve_zone("unlocker", username) == "amazonunlocker"


def test_explicit_zone_wins_over_username_zone() -> None:
    username = "brd-customer-test-zone-amazonunlocker"

    assert _resolve_zone("customzone", username) == "customzone"


def test_proxy_username_gets_zip_targeting_when_requested() -> None:
    username = "brd-customer-test-zone-amazonunlocker-country-us"

    assert _with_zip_targeting(username, "94027") == (
        "brd-customer-test-zone-amazonunlocker-country-us-zip-94027"
    )


def test_proxy_url_percent_encodes_password_and_zip_targeting() -> None:
    client = UnlockerClient(
        brightdata_username="brd-customer-test-zone-amazonunlocker",
        brightdata_password="secret=value",
        brightdata_host="proxy.example.test",
        brightdata_port=22225,
    )

    proxy_url = client._proxy_url_for_country("US", postal_code="94027")

    assert proxy_url is not None
    assert "country-us-zip-94027" in proxy_url
    assert "secret%3Dvalue" in proxy_url
