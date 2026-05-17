"""Canonical browser header builder.

The Coordinator creates one canonical fingerprint profile for an experiment.
Region selection must happen in proxy/routing metadata, never in browser
feature headers. This prevents device-fingerprint drift from contaminating
regional price comparisons.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from shadowbuyer.models.experiment import FingerprintProfile


DEFAULT_SEC_CH_UA = '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"'
DEFAULT_SEC_CH_UA_PLATFORM = '"Windows"'


DEFAULT_FINGERPRINT = FingerprintProfile(
    user_agent=(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    accept_language="en-US,en;q=0.9",
    extra_headers={
        "sec-ch-ua": DEFAULT_SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": DEFAULT_SEC_CH_UA_PLATFORM,
        "Upgrade-Insecure-Requests": "1",
    },
)


@dataclass(frozen=True)
class CanonicalHeadersBuilder:
    """Build immutable canonical headers from one fingerprint profile."""

    profile: FingerprintProfile = field(default_factory=lambda: DEFAULT_FINGERPRINT)

    def build(self) -> Mapping[str, str]:
        """Return browser feature headers that are identical for all regions."""

        headers: dict[str, str] = {
            "User-Agent": self.profile.user_agent,
            "Accept": self.profile.accept,
            "Accept-Language": self.profile.accept_language,
            "Accept-Encoding": self.profile.accept_encoding,
            "sec-ch-ua": DEFAULT_SEC_CH_UA,
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": DEFAULT_SEC_CH_UA_PLATFORM,
            "Upgrade-Insecure-Requests": "1",
        }
        headers.update(self.profile.extra_headers)
        return MappingProxyType(headers)

    def build_for_region(self, region: str) -> Mapping[str, str]:
        """Return canonical headers for a region without encoding region drift.

        The region argument is accepted so call sites can be explicit about the
        audit condition being dispatched. It intentionally does not affect any
        browser feature header.
        """

        _ = region
        return self.build()


def build_headers(profile: FingerprintProfile = DEFAULT_FINGERPRINT) -> dict[str, str]:
    """Return a mutable copy of canonical headers for HTTP clients.

    Existing Worker code expects a dict. The values are still produced by the
    canonical builder and must not be modified by Worker implementations.
    """

    return dict(CanonicalHeadersBuilder(profile=profile).build())


def build_headers_for_region(
    region: str,
    profile: FingerprintProfile = DEFAULT_FINGERPRINT,
) -> dict[str, str]:
    """Return headers for a region while preserving identical fingerprinting."""

    return dict(CanonicalHeadersBuilder(profile=profile).build_for_region(region))
