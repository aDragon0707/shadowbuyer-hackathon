"""Report and manifest contracts for audit outputs."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from shadowbuyer.models.capture import CaptureStatus, DOMSubtreeHashes
from shadowbuyer.models.metadata import (
    DueDiligenceChecklistItem,
    FXRateRecord,
    GeoPreflightRecord,
    RegulatoryContextRecord,
    StudyDesignMetadata,
)


SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


class DisparityLabel(str, Enum):
    """Reviewer labels without legal conclusions."""

    NO_DISPARITY = "no_disparity"
    PRICE_DISPARITY = "price_disparity"
    CONDITIONS_DISPARITY = "conditions_disparity"
    PROMOTION_DISPARITY = "promotion_disparity"
    FEE_TRANSPARENCY_ASYMMETRY = "fee_transparency_asymmetry"
    INSUFFICIENT_DATA = "insufficient_data"
    INCONCLUSIVE = "inconclusive"


class CountryAggregate(BaseModel):
    """Per-country aggregate including failed samples."""

    country: str
    n_success: int = Field(..., ge=0)
    n_failed: int = Field(..., ge=0)
    price_amounts: list[float] = Field(default_factory=list)
    price_basis: str = Field(
        "normalized_usd_price",
        description="Basis for price_amounts and aggregate statistics.",
    )
    mean_price: float | None = None
    median_price: float | None = None
    std_price: float | None = None
    gross_price_amounts: list[float] = Field(
        default_factory=list,
        description=(
            "Derived gross-estimate USD values from visible mandatory taxes/fees. "
            "Reported separately from primary displayed normalized price arrays."
        ),
    )
    gross_price_basis: str = "gross_price_usd_estimate"
    mean_gross_price: float | None = None
    median_gross_price: float | None = None
    base_price_amounts: list[float] = Field(
        default_factory=list,
        description=(
            "Derived tax/fee-stripped base-rate USD values. Null base estimates "
            "are omitted here but remain explicit in extraction records."
        ),
    )
    base_price_basis: str = "base_price_usd_estimate"
    mean_base_price: float | None = None
    median_base_price: float | None = None


class StatTestResult(BaseModel):
    """One statistical test result."""

    test_name: str
    statistic: float
    p_value: float = Field(..., ge=0, le=1)
    significant: bool
    note: str = ""


class PairwiseDifference(BaseModel):
    """Effect-size summary for one country-pair comparison."""

    country_a: str
    country_b: str
    mean_difference: float | None = Field(
        None,
        description="mean(country_b) - mean(country_a).",
    )
    median_difference: float | None = Field(
        None,
        description="median(country_b) - median(country_a).",
    )
    relative_mean_difference_pct: float | None = None
    p_value: float | None = Field(None, ge=0, le=1)
    confidence: float | None = Field(
        None,
        ge=0,
        le=1,
        description="Convenience score 1 - p_value, not a legal confidence claim.",
    )
    is_significant: bool = False


class ConditionEquivalenceCheck(BaseModel):
    """Cross-country same-offer condition equivalence gate."""

    field: str
    equivalent: bool
    values_by_country: dict[str, list[str | bool | None]] = Field(default_factory=dict)
    note: str = ""


class ConditionEquivalenceSummary(BaseModel):
    """Reviewer gate for interpreting same-offer price comparisons."""

    evaluated: bool = False
    equivalent: bool = False
    checks: list[ConditionEquivalenceCheck] = Field(default_factory=list)
    blocking_fields: list[str] = Field(default_factory=list)
    methodology_note: str = ""


class StatisticalSummary(BaseModel):
    """Final statistical summary for a bounded experiment."""

    experiment_id: str = Field(..., min_length=1)
    generated_at: datetime = Field(default_factory=utc_now)
    countries: list[str] = Field(default_factory=list)
    aggregates: list[CountryAggregate] = Field(default_factory=list)
    tests: list[StatTestResult] = Field(default_factory=list)
    supplementary_tests: list[StatTestResult] = Field(
        default_factory=list,
        description=(
            "Non-primary lens tests, e.g. gross_price_usd_estimate or "
            "base_price_usd_estimate. These do not drive primary labels."
        ),
    )
    alpha: float = Field(0.05, gt=0, lt=1)
    primary_inference: str = Field(
        "non_parametric",
        description="Primary inference family when assumptions are weak.",
    )
    nonparametric_preferred: bool = True
    repeated_sampling_used: bool = True
    fingerprint_controlled: bool = True
    n_total_samples: int = Field(0, ge=0)
    n_failed_samples: int = Field(0, ge=0)
    methodology_notes: list[str] = Field(default_factory=list)
    condition_equivalence: ConditionEquivalenceSummary | None = None
    fx_rate_records: list[FXRateRecord] = Field(default_factory=list)
    study_design: StudyDesignMetadata = Field(default_factory=StudyDesignMetadata)
    regulatory_context_records: list[RegulatoryContextRecord] = Field(default_factory=list)
    due_diligence_checklist: list[DueDiligenceChecklistItem] = Field(default_factory=list)


class ManifestRecord(BaseModel):
    """Tamper-evident manifest entry for one capture and its derivatives."""

    record_id: str = Field(..., min_length=1)
    experiment_id: str = Field(..., min_length=1)
    capture_id: str = Field(..., min_length=1)
    country: str = Field(..., min_length=2, max_length=2)
    sample_index: int = Field(..., ge=0)
    status: CaptureStatus
    html_path: Path
    html_sha256: str
    screenshot_path: Path
    screenshot_sha256: str
    dom_subtree_hashes: DOMSubtreeHashes = Field(default_factory=DOMSubtreeHashes)
    extraction_id: str | None = None
    extraction_source_hash: str | None = None
    report_id: str | None = None
    report_path: Path | None = None
    report_sha256: str | None = None
    manifest_path: Path | None = None
    manifest_sha256: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        """Normalize country code for manifest grouping."""

        return value.strip().upper()

    @field_validator(
        "html_sha256",
        "screenshot_sha256",
        "extraction_source_hash",
        "report_sha256",
        "manifest_sha256",
    )
    @classmethod
    def validate_optional_sha256(cls, value: str | None) -> str | None:
        """Require SHA-256 digests wherever hashes are present."""

        if value is None:
            return None
        if not SHA256_RE.fullmatch(value):
            raise ValueError("value must be a 64-character SHA-256 hex digest")
        return value.lower()


class DisparityReport(BaseModel):
    """AuditReviewer output combining labels, tests, and evidence pointers."""

    report_id: str
    experiment_id: str
    generated_at: datetime

    countries: list[str]
    aggregates: list[CountryAggregate]
    stat_tests: list[StatTestResult] = Field(default_factory=list)
    supplementary_stat_tests: list[StatTestResult] = Field(default_factory=list)
    statistical_summary: StatisticalSummary | None = None
    pairwise_differences: list[PairwiseDifference] = Field(default_factory=list)
    condition_equivalence: ConditionEquivalenceSummary | None = None
    is_significant: bool = False
    primary_p_value: float | None = Field(None, ge=0, le=1)
    confidence: float | None = Field(
        None,
        ge=0,
        le=1,
        description="1 - primary_p_value for the strongest non-parametric test.",
    )
    max_abs_mean_difference: float | None = Field(None, ge=0)
    max_abs_median_difference: float | None = Field(None, ge=0)

    # Labels describe substantive audit findings, not legal discrimination.
    labels: list[DisparityLabel] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)

    # Evidence manifest reference.
    evidence_manifest_path: Path | None = None
    evidence_manifest_sha256: str | None = None
    report_sha256: str | None = None

    # Run-level methodology metadata.
    geo_preflight_records: list[GeoPreflightRecord] = Field(default_factory=list)
    fx_rate_records: list[FXRateRecord] = Field(default_factory=list)
    study_design: StudyDesignMetadata = Field(default_factory=StudyDesignMetadata)
    regulatory_context_records: list[RegulatoryContextRecord] = Field(default_factory=list)
    due_diligence_checklist: list[DueDiligenceChecklistItem] = Field(default_factory=list)

    # Metadata for downstream graph loader.
    jitter_disclosed: bool = True
    fingerprint_controlled: bool = True
    repeated_sampling_used: bool = True
    n_countries: int = 0
    n_total_samples: int = 0


AuditReport = DisparityReport
