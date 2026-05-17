"""Run-level methodology metadata contracts."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator


SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


class GeoPreflightRecord(BaseModel):
    """Observed exit geography before audit capture begins."""

    expected_country: str = Field(..., min_length=2, max_length=2)
    observed_country: str | None = Field(None, min_length=2, max_length=2)
    expected_postal_code: str | None = None
    observed_postal_code: str | None = None
    target_region: str | None = None
    audit_group_key: str | None = None
    ip: str | None = None
    city: str | None = None
    region: str | None = None
    timezone: str | None = None
    http_status_code: int | None = None
    response_time_ms: int | None = Field(None, ge=0)
    preflight_url: str | None = None
    checked_at: datetime = Field(default_factory=utc_now)
    passed: bool | None = None
    response_sha256: str | None = Field(
        None,
        description="SHA-256 of the geo preflight response body, when captured.",
    )

    @field_validator("expected_country", "observed_country")
    @classmethod
    def normalize_country(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None

    @field_validator(
        "expected_postal_code",
        "observed_postal_code",
        "target_region",
        "audit_group_key",
    )
    @classmethod
    def normalize_optional_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "_".join(value.strip().split())
        return cleaned or None

    @field_validator("response_sha256")
    @classmethod
    def validate_response_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not SHA256_RE.fullmatch(value):
            raise ValueError("value must be a 64-character SHA-256 hex digest")
        return value.lower()


class FXRateRecord(BaseModel):
    """Explicit FX conversion policy used by an audit run."""

    currency_code: str = Field(..., min_length=3, max_length=3)
    rate_to_usd: float = Field(..., ge=0)
    source: str = Field(..., min_length=1)
    captured_at: datetime = Field(default_factory=utc_now)
    in_audit_loop: bool = Field(
        False,
        description=(
            "False means the rate was declared statically before the audit loop, "
            "not fetched live per sample."
        ),
    )

    @field_validator("currency_code")
    @classmethod
    def normalize_currency_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("currency_code must not be empty")
        return cleaned


class RegulatoryContextRecord(BaseModel):
    """Country-level policy context for transparency-asymmetry analysis.

    This is methodology metadata, not a legal conclusion. It lets later reports
    group countries by disclosure-regime context without claiming that any
    captured page is lawful or unlawful.
    """

    country_code: str = Field(..., min_length=2, max_length=2)
    regulatory_strength: str = Field(
        "unknown",
        description="strong, transitional, weak, reference, or unknown.",
    )
    region_group: str = Field(
        "unknown",
        description="Analytical grouping such as EU/UK, SG, US, or unknown.",
    )
    disclosure_expectation: str = Field(
        "unknown",
        description="Expected price-disclosure norm used for research grouping.",
    )
    source_name: str | None = None
    source_url: str | None = None
    note: str = Field(
        "",
        description="Methodology note; must not assert a legal finding.",
    )

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 2:
            raise ValueError("country_code must be ISO alpha-2")
        return cleaned

    @field_validator("regulatory_strength", "region_group", "disclosure_expectation")
    @classmethod
    def normalize_label(cls, value: str) -> str:
        cleaned = "_".join(value.strip().lower().split())
        return cleaned or "unknown"


class StudyDesignMetadata(BaseModel):
    """Run-level research design metadata for longitudinal audit programs."""

    study_phase: str = Field(
        "cross_section",
        description=(
            "cross_section, time_stability, third_country_control, "
            "dynamic_requery, checkin_proximity, or robustness."
        ),
    )
    time_window_label: str | None = Field(
        None,
        description="Human label such as peak, off_peak, baseline, or 24h_repeat.",
    )
    longitudinal_anchor_experiment_id: str | None = Field(
        None,
        description="Prior experiment id this run is intended to replicate or extend.",
    )
    dynamic_trigger: str | None = Field(
        None,
        description="Optional trigger under test, e.g. repeated_query or checkin_proximity.",
    )
    committee_facing_claim: str = Field(
        "transparency_asymmetry_measurement",
        description="Claim family this run is designed to support.",
    )

    @field_validator(
        "study_phase",
        "time_window_label",
        "dynamic_trigger",
        "committee_facing_claim",
    )
    @classmethod
    def normalize_optional_labels(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "_".join(value.strip().lower().split())
        return cleaned or None


class DueDiligenceChecklistItem(BaseModel):
    """One defensibility checkpoint for fund/agency/academic review."""

    item_id: str = Field(..., min_length=1)
    area: str = Field(..., min_length=1)
    status: str = Field(
        "planned",
        description="planned, satisfied, needs_review, blocked, or not_applicable.",
    )
    note: str = ""

    @field_validator("item_id", "area", "status")
    @classmethod
    def normalize_due_diligence_label(cls, value: str) -> str:
        cleaned = "_".join(value.strip().lower().split())
        if not cleaned:
            raise ValueError("value must not be empty")
        return cleaned


def default_regulatory_context_records(
    countries: list[str],
) -> list[RegulatoryContextRecord]:
    """Return conservative policy-context records for known audit countries."""

    records: list[RegulatoryContextRecord] = []
    for raw_country in countries:
        country = raw_country.strip().upper()
        if not country:
            continue
        records.append(_default_regulatory_context(country))
    return records


def _default_regulatory_context(country: str) -> RegulatoryContextRecord:
    if country in {"GB", "UK"}:
        return RegulatoryContextRecord(
            country_code="GB",
            regulatory_strength="strong",
            region_group="UK",
            disclosure_expectation="mandatory_fee_frontloading_expected",
            source_name="UK CMA price transparency guidance",
            source_url=(
                "https://www.gov.uk/government/publications/"
                "price-transparency-cma209/"
                "providing-clear-and-accurate-information-about-prices-summary"
            ),
            note=(
                "Research grouping only: UK guidance is used as policy context "
                "for price-transparency expectations, not as a legal conclusion."
            ),
        )
    if country in {"DE", "FR", "NL", "ES", "IT", "IE"}:
        return RegulatoryContextRecord(
            country_code=country,
            regulatory_strength="strong",
            region_group="EU",
            disclosure_expectation="clear_total_price_display_expected",
            source_name="European Commission Price Indication Directive",
            source_url=(
                "https://commission.europa.eu/law/law-topic/"
                "consumer-protection-law/unfair-commercial-practices-and-"
                "price-indication/price-indication-directive_en"
            ),
            note=(
                "Research grouping only: EU price-indication context is used "
                "for regulatory-strength comparison, not as a legal finding."
            ),
        )
    if country == "US":
        return RegulatoryContextRecord(
            country_code="US",
            regulatory_strength="transitional",
            region_group="US",
            disclosure_expectation="junk_fee_enforcement_focus",
            source_name="FTC Junk Fees Rule and dark-patterns materials",
            source_url=(
                "https://www.ftc.gov/news-events/news/press-releases/"
                "2024/12/federal-trade-commission-announces-bipartisan-rule-"
                "banning-junk-ticket-hotel-fees"
            ),
            note=(
                "Research grouping only: US context is relevant to junk-fee "
                "and drip-pricing policy debates; captured samples are not "
                "classified as unlawful."
            ),
        )
    if country == "SG":
        return RegulatoryContextRecord(
            country_code="SG",
            regulatory_strength="reference",
            region_group="SG",
            disclosure_expectation="observed_all_in_display_reference",
            source_name="Observed audit behavior",
            source_url=None,
            note=(
                "Reference context from observed all-in display behavior in "
                "the current Booking audit; not a Singapore legal conclusion."
            ),
        )
    return RegulatoryContextRecord(
        country_code=country,
        regulatory_strength="unknown",
        region_group="unknown",
        disclosure_expectation="unknown",
        source_name=None,
        source_url=None,
        note="No default regulatory context assigned; researcher review required.",
    )
