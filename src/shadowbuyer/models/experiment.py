"""Experiment-level Pydantic contracts.

The Coordinator owns these contracts. Workers receive only derived task and
request contexts, and must not mutate fingerprint or timing metadata.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator

from shadowbuyer.models.metadata import (
    DueDiligenceChecklistItem,
    GeoPreflightRecord,
    RegulatoryContextRecord,
    StudyDesignMetadata,
    default_regulatory_context_records,
)


class JitterPolicy(BaseModel):
    """Dispatch jitter policy.

    Jitter is disclosed timing metadata only. It must never alter the
    canonical fingerprint, headers, viewport, or trace context.
    """

    enabled: bool = Field(True, description="Whether dispatch jitter is enabled.")
    max_ms: int = Field(
        800,
        ge=0,
        description="Maximum dispatch-only jitter in milliseconds.",
    )


class ScreenshotPolicy(BaseModel):
    """Route D visual evidence policy."""

    required: bool = Field(
        True,
        description="Audit-grade captures require screenshots as visual anchors.",
    )
    format: str = Field("png", description="Rendered screenshot image format.")
    full_page: bool = Field(True, description="Whether screenshots capture full page state.")


class FingerprintProfile(BaseModel):
    """Canonical browser fingerprint issued by Coordinator.

    Workers consume this profile through a request context. They must not
    generate or mutate it independently.
    """

    user_agent: str = Field(..., min_length=1)
    accept_language: str = Field(..., min_length=1)
    accept: str = Field(
        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    )
    accept_encoding: str = Field("gzip, deflate, br")
    extra_headers: dict[str, str] = Field(default_factory=dict)


class GeoTarget(BaseModel):
    """Specific proxy-routing target inside an experiment.

    Country-only targets preserve the original cross-country design. Postal-code
    targets let one country be split into audited local markets without letting
    Workers invent routing metadata.
    """

    country: str = Field(..., min_length=2, max_length=2)
    region_label: str | None = Field(
        None,
        description="Research label such as atherton_high_income.",
    )
    city: str | None = Field(
        None,
        description="Optional provider routing hint; must be Coordinator-issued.",
    )
    state: str | None = Field(
        None,
        description="Optional provider routing hint; must be Coordinator-issued.",
    )
    postal_code: str | None = Field(
        None,
        description="Optional ZIP/postal code requested from the proxy provider.",
    )
    audit_group_key: str | None = Field(
        None,
        description="Stable group key used for stats when country alone is insufficient.",
    )

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 2:
            raise ValueError("country must be ISO alpha-2")
        return cleaned

    @field_validator("region_label", "city", "state", "postal_code", "audit_group_key")
    @classmethod
    def normalize_optional_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "_".join(value.strip().split())
        return cleaned or None

    @model_validator(mode="after")
    def fill_audit_group_key(self) -> "GeoTarget":
        if self.audit_group_key:
            return self
        parts = [self.country]
        if self.postal_code:
            parts.append(self.postal_code)
        if self.region_label:
            parts.append(self.region_label)
        self.audit_group_key = "_".join(parts)
        return self


class ExperimentConfig(BaseModel):
    """Top-level research configuration for one bounded audit run."""

    experiment_id: str = Field(..., min_length=1)
    target_url_template: str = Field(
        ...,
        min_length=1,
        description="Target URL or URL template. {country} may be interpolated.",
    )
    countries: list[str] = Field(
        ...,
        min_length=1,
        description="ISO-3166 alpha-2 country codes included in the run.",
    )
    geo_targets: list[GeoTarget] = Field(
        default_factory=list,
        description=(
            "Coordinator-issued routing targets. Defaults to one country-only "
            "target per country; postal-code targets are used for demographic "
            "audits inside one country."
        ),
    )
    repetitions_per_country: int = Field(
        10,
        ge=1,
        description="Repeated samples per country within the sampling window.",
    )
    sampling_window_seconds: int = Field(
        600,
        ge=1,
        description="Bounded run window used to resist one-shot comparison claims.",
    )
    fingerprint_profile: FingerprintProfile
    jitter_policy: JitterPolicy = Field(default_factory=JitterPolicy)
    screenshot_policy: ScreenshotPolicy = Field(default_factory=ScreenshotPolicy)
    max_workers: int = Field(
        3,
        ge=1,
        le=4,
        description="Active worker cap; hackathon country probes may use up to 4.",
    )
    notes: str = Field("", description="Methodology notes attached to the run.")
    target_room_title: str | None = Field(
        None,
        description=(
            "Optional target room title used to gate extraction to one same-offer "
            "DOM block, e.g. Grand Luxe Room."
        ),
    )
    geo_preflight_records: list[GeoPreflightRecord] = Field(
        default_factory=list,
        description=(
            "Exit-geo preflight observations captured before Booking sampling. "
            "Empty only when preflight was skipped or failed before report creation."
        ),
    )
    study_design: StudyDesignMetadata = Field(
        default_factory=StudyDesignMetadata,
        description="Research design metadata for longitudinal/policy runs.",
    )
    regulatory_context_records: list[RegulatoryContextRecord] = Field(
        default_factory=list,
        description=(
            "Country-level policy-context metadata for regulatory-arbitrage "
            "analysis. This is not a legal conclusion."
        ),
    )
    due_diligence_checklist: list[DueDiligenceChecklistItem] = Field(
        default_factory=list,
        description=(
            "Planned or completed defensibility checks for academic, agency, "
            "fund, or hotel-group due diligence."
        ),
    )

    @field_validator("countries")
    @classmethod
    def normalize_country_codes(cls, countries: list[str]) -> list[str]:
        """Normalize and validate country codes without inferring missing data."""

        normalized = [country.strip().upper() for country in countries if country.strip()]
        if not normalized:
            raise ValueError("at least one country code is required")
        invalid = [country for country in normalized if len(country) != 2]
        if invalid:
            raise ValueError(f"country codes must be ISO alpha-2: {invalid}")
        return normalized

    @field_validator("target_room_title")
    @classmethod
    def normalize_target_room_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

    @model_validator(mode="after")
    def fill_policy_metadata(self) -> "ExperimentConfig":
        if not self.geo_targets:
            self.geo_targets = [GeoTarget(country=country) for country in self.countries]
        else:
            target_countries = []
            for target in self.geo_targets:
                if target.country not in target_countries:
                    target_countries.append(target.country)
            if target_countries:
                self.countries = target_countries
        if not self.regulatory_context_records:
            self.regulatory_context_records = default_regulatory_context_records(
                self.countries
            )
        return self


# Backward-compatible name used by the existing skeleton.
ExperimentPlan = ExperimentConfig
