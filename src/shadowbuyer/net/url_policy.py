"""URL policy helpers for currency-native Booking sampling.

Audit runs must not force Booking into a requested display currency. Currency
selection is part of the user-visible regional outcome, so target URLs are
scrubbed before dispatch and before the network client sends them.
"""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


FORCED_CURRENCY_QUERY_KEYS = frozenset(
    {
        "currency",
        "currency_code",
        "selected_currency",
        "selected_currency_code",
        "changed_currency",
    }
)


def is_forced_currency_param(key: str) -> bool:
    """Return whether a query parameter explicitly selects display currency."""

    normalized = key.strip().lower().replace("-", "_")
    return normalized in FORCED_CURRENCY_QUERY_KEYS or "currency" in normalized


def forced_currency_params(url: str) -> list[str]:
    """List forced-currency query parameter names present in a URL."""

    query = urlsplit(url).query
    if not query:
        return []
    return [key for key, _ in parse_qsl(query, keep_blank_values=True) if is_forced_currency_param(key)]


def strip_forced_currency_params(url: str) -> str:
    """Remove explicit currency selectors while preserving other URL params."""

    parts = urlsplit(url)
    if not parts.query:
        return url

    pairs = parse_qsl(parts.query, keep_blank_values=True)
    filtered = [(key, value) for key, value in pairs if not is_forced_currency_param(key)]
    if len(filtered) == len(pairs):
        return url

    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(filtered, doseq=True),
            parts.fragment,
        )
    )
