"""Static FX preprocessing for native-currency price evidence.

This layer converts explicitly captured regional display prices into a common
USD basis before statistical testing. It does not fetch live rates during an
audit run, so repeated samples in a bounded window share the same conversion
policy.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from shadowbuyer.models.metadata import FXRateRecord


SGD_TO_USD_RATE = 0.74
USD_TO_USD_RATE = 1.0
GBP_TO_USD_RATE = 1.3751
EUR_TO_USD_RATE = 1.1929
FX_RATE_SOURCE = "static_offshore_midpoint"

SUPPORTED_USD_RATES: Mapping[str, float] = {
    "EUR": EUR_TO_USD_RATE,
    "GBP": GBP_TO_USD_RATE,
    "USD": USD_TO_USD_RATE,
    "SGD": SGD_TO_USD_RATE,
}

_CURRENCY_SYMBOLS_TO_CODE = {
    "$": "USD",
    "US$": "USD",
    "USD": "USD",
    "S$": "SGD",
    "SGD": "SGD",
    "£": "GBP",
    "GBP": "GBP",
    "€": "EUR",
    "EUR": "EUR",
    "HK$": "HKD",
    "CNY": "CNY",
    "RMB": "CNY",
}


def normalize_currency_code(raw_currency: str | None) -> str | None:
    """Map captured currency tokens such as ``S$`` or ``US$`` to ISO codes."""

    if raw_currency is None:
        return None
    token = " ".join(raw_currency.strip().upper().split())
    if not token:
        return None
    return _CURRENCY_SYMBOLS_TO_CODE.get(token, token)


def normalize_price_to_usd(
    raw_currency: str | None,
    raw_price: float | None,
    *,
    rates: Mapping[str, float] = SUPPORTED_USD_RATES,
) -> float | None:
    """Convert an explicitly captured native-currency price into USD."""

    if raw_price is None:
        return None
    price = float(raw_price)
    if not math.isfinite(price) or price < 0:
        return None

    code = normalize_currency_code(raw_currency)
    if code is None:
        return None
    rate = rates.get(code)
    if rate is None:
        return None
    return price * rate


def normalize_price_fields(
    raw_currency: str | None,
    raw_price: float | None,
) -> tuple[str | None, float | None, float | None]:
    """Return ``(currency_code, raw_price, normalized_usd_price)``."""

    currency_code = normalize_currency_code(raw_currency)
    normalized = normalize_price_to_usd(currency_code, raw_price)
    return currency_code, raw_price, normalized


def current_fx_rate_records(
    *,
    rates: Mapping[str, float] = SUPPORTED_USD_RATES,
    source: str = FX_RATE_SOURCE,
) -> list[FXRateRecord]:
    """Return the explicit static FX records used for USD normalization."""

    return [
        FXRateRecord(currency_code=currency_code, rate_to_usd=rate, source=source)
        for currency_code, rate in sorted(rates.items())
    ]
