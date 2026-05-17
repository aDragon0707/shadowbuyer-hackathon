"""Bright Data Unlocker async HTTP client."""

from __future__ import annotations

import logging
import os
from typing import NamedTuple
from urllib.parse import quote

import aiohttp

from shadowbuyer.config import get_settings
from shadowbuyer.net.diagnostics import (
    create_gateway_tcp_connector,
    log_baseline_latency,
)
from shadowbuyer.net.url_policy import strip_forced_currency_params

logger = logging.getLogger(__name__)

DEFAULT_CONNECT_TIMEOUT_SECONDS = 90
DEFAULT_TOTAL_TIMEOUT_SECONDS = 120


class FetchResult(NamedTuple):
    status_code: int
    html: bytes
    headers_received: dict[str, str]
    response_time_ms: int


class UnlockerClient:
    """Thin async wrapper around the Bright Data Unlocker API.

    Workers call `fetch`; they never mutate the headers dict passed in.
    """

    def __init__(
        self,
        api_key: str | None = None,
        endpoint: str | None = None,
        timeout_seconds: int = DEFAULT_CONNECT_TIMEOUT_SECONDS,
        total_timeout_seconds: int = DEFAULT_TOTAL_TIMEOUT_SECONDS,
        trust_env: bool = False,
        brightdata_username: str | None = None,
        brightdata_password: str | None = None,
        brightdata_host: str | None = None,
        brightdata_port: int | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = _clean_credential(api_key or settings.brightdata_api_key)
        self._endpoint = _clean_credential(endpoint or settings.brightdata_unlocker_endpoint)
        self._brightdata_username = _clean_credential(
            brightdata_username or settings.brightdata_username
        )
        self._brightdata_password = _clean_credential(
            brightdata_password or settings.brightdata_password
        )
        self._brightdata_host = _clean_credential(
            brightdata_host or settings.brightdata_host or "brd.superproxy.io"
        )
        self._brightdata_port = brightdata_port or settings.brightdata_port or 22225
        self._brightdata_zone = _resolve_zone(
            settings.brightdata_zone,
            self._brightdata_username,
        )
        self._proxy_url = _build_proxy_url(
            self._brightdata_username,
            self._brightdata_password,
            self._brightdata_host,
            self._brightdata_port,
        )
        self._trust_env = False
        self._timeout = aiohttp.ClientTimeout(
            total=total_timeout_seconds,
            connect=timeout_seconds,
            sock_connect=timeout_seconds,
            sock_read=timeout_seconds,
        )
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> "UnlockerClient":
        cleared = clear_python_proxy_env()
        if cleared:
            logger.warning(
                "Cleared Python proxy env before aiohttp startup: %s",
                ", ".join(cleared),
            )
        if trust_env := self._trust_env:
            logger.warning("Unexpected trust_env=%s; forcing trust_env=False", trust_env)
            self._trust_env = False
        logger.info(
            "Unlocker trust_env=False; Python will not use local HTTP_PROXY/HTTPS_PROXY. "
            "Global TUN routing remains OS-level."
        )
        if self._proxy_url:
            logger.info(
                "Bright Data proxy path enabled: host=%s port=%s zone=%s "
                "country targeting is applied per request.",
                self._brightdata_host,
                self._brightdata_port,
                self._brightdata_zone,
            )
        else:
            logger.info(
                "Bright Data REST API path enabled: endpoint=%s zone=%s.",
                self._endpoint,
                self._brightdata_zone,
            )

        baseline_ms = await log_baseline_latency()
        if baseline_ms is not None and baseline_ms > 500:
            logger.warning(
                "High baseline latency detected (%.0fms). Current timeout policy: %s",
                baseline_ms,
                self._timeout,
            )

        self._session = aiohttp.ClientSession(
            timeout=self._timeout,
            trust_env=False,
            connector=create_gateway_tcp_connector(ssl=False),
        )
        return self

    async def __aexit__(self, *_) -> None:
        if self._session:
            await self._session.close()

    async def fetch(
        self,
        url: str,
        canonical_headers: dict[str, str],
        country: str,
        postal_code: str | None = None,
        city: str | None = None,
        state: str | None = None,
    ) -> FetchResult:
        """Fetch URL via Bright Data Unlocker.  Headers are passed as-is."""
        if self._session is None:
            raise RuntimeError("UnlockerClient must be used as async context manager")

        import time

        url = strip_forced_currency_params(url)
        payload = {
            "zone": self._brightdata_zone,
            "url": url,
            "country": country.lower(),
            "format": "raw",
        }
        if postal_code:
            payload["zip"] = postal_code

        request_headers = {
            **canonical_headers,
        }

        t0 = time.monotonic()
        proxy_url = self._proxy_url_for_country(
            country,
            postal_code=postal_code,
            city=city,
            state=state,
        )
        if proxy_url:
            async with self._session.get(
                url,
                headers=request_headers,
                proxy=proxy_url,
            ) as resp:
                body = await resp.read()
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                resp_headers = dict(resp.headers)
                logger.debug(
                    "Unlocker proxy fetch %s [%s] status=%d elapsed=%dms",
                    url, country, resp.status, elapsed_ms,
                )
                return FetchResult(
                    status_code=resp.status,
                    html=body,
                    headers_received=resp_headers,
                    response_time_ms=elapsed_ms,
                )

        request_headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            **canonical_headers,
        }
        async with self._session.post(
            self._endpoint,
            json=payload,
            headers=request_headers,
        ) as resp:
            body = await resp.read()
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            resp_headers = dict(resp.headers)
            logger.debug(
                "Unlocker fetch %s [%s] status=%d elapsed=%dms",
                url, country, resp.status, elapsed_ms,
            )
            return FetchResult(
                status_code=resp.status,
                html=body,
                headers_received=resp_headers,
                response_time_ms=elapsed_ms,
            )

    def _proxy_url_for_country(
        self,
        country: str,
        *,
        postal_code: str | None = None,
        city: str | None = None,
        state: str | None = None,
    ) -> str | None:
        username = _format_targeting_token(
            self._brightdata_username,
            country=country,
            postal_code=postal_code,
            city=city,
            state=state,
        )
        username = _with_country_targeting(username, country)
        username = _with_state_targeting(username, state)
        username = _with_city_targeting(username, city)
        username = _with_zip_targeting(username, postal_code)
        password = _format_targeting_token(
            self._brightdata_password,
            country=country,
            postal_code=postal_code,
            city=city,
            state=state,
        )
        return _build_proxy_url(
            username,
            password,
            self._brightdata_host,
            self._brightdata_port,
        )


def _clean_credential(value: str) -> str:
    return value.strip().strip("\"'")


def _build_proxy_url(
    username: str,
    password: str,
    host: str,
    port: int,
) -> str | None:
    if not username or not password:
        return None
    return (
        f"http://{quote(username, safe='')}:{quote(password, safe='')}"
        f"@{host}:{port}"
    )


def _format_country_token(value: str, country: str) -> str:
    normalized = country.strip()
    return (
        value.replace("{country}", normalized.lower())
        .replace("{COUNTRY}", normalized.upper())
        .replace("{country_lower}", normalized.lower())
        .replace("{country_upper}", normalized.upper())
    )


def _format_targeting_token(
    value: str,
    *,
    country: str,
    postal_code: str | None = None,
    city: str | None = None,
    state: str | None = None,
) -> str:
    formatted = _format_country_token(value, country)
    replacements = {
        "{postal_code}": postal_code or "",
        "{zip_code}": postal_code or "",
        "{zip}": postal_code or "",
        "{city}": _provider_token(city),
        "{state}": _provider_token(state),
    }
    for marker, replacement in replacements.items():
        formatted = formatted.replace(marker, replacement)
    return formatted


def _with_country_targeting(username: str, country: str) -> str:
    """Ensure Bright Data SuperProxy username targets the requested country."""

    if not username:
        return username
    lowered = username.lower()
    if "-country-" in lowered:
        return username
    normalized_country = country.strip().lower()
    if not normalized_country:
        return username
    return f"{username}-country-{normalized_country}"


def _with_state_targeting(username: str, state: str | None) -> str:
    if not username or not state:
        return username
    lowered = username.lower()
    if "-state-" in lowered:
        return username
    token = _provider_token(state)
    return f"{username}-state-{token}" if token else username


def _with_city_targeting(username: str, city: str | None) -> str:
    if not username or not city:
        return username
    lowered = username.lower()
    if "-city-" in lowered:
        return username
    token = _provider_token(city)
    return f"{username}-city-{token}" if token else username


def _with_zip_targeting(username: str, postal_code: str | None) -> str:
    """Ensure proxy username carries a ZIP/postal routing token when provided."""

    if not username or not postal_code:
        return username
    lowered = username.lower()
    if "-zip-" in lowered:
        return username
    token = _provider_token(postal_code)
    return f"{username}-zip-{token}" if token else username


def _provider_token(value: str | None) -> str:
    if not value:
        return ""
    return "".join(ch.lower() for ch in value.strip() if ch.isalnum())


def _resolve_zone(configured_zone: str, username: str) -> str:
    """Prefer explicit BRIGHTDATA_ZONE, with username zone as a fallback."""

    configured = _clean_credential(configured_zone)
    extracted = _extract_zone_from_username(username)
    if extracted and configured in {"", "unlocker"}:
        return extracted
    return configured or extracted or "unlocker"


def _extract_zone_from_username(username: str) -> str | None:
    marker = "-zone-"
    if marker not in username:
        return None
    tail = username.split(marker, 1)[1]
    return tail.split("-", 1)[0] or None


def clear_python_proxy_env() -> list[str]:
    cleared: list[str] = []
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        if key in os.environ:
            os.environ.pop(key, None)
            cleared.append(key)
    return cleared
