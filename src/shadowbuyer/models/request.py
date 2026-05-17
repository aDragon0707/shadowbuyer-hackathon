"""Request-level contracts for Coordinator-issued work."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from shadowbuyer.models.experiment import FingerprintProfile


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


class CanonicalRequestContext(BaseModel):
    """Immutable request context issued by Coordinator.

    This context carries the canonical fingerprint and trace metadata. Workers
    consume it as read-only input and must not regenerate headers or profiles.
    """

    trace_id: str = Field(..., min_length=1)
    experiment_id: str = Field(..., min_length=1)
    issued_at: datetime = Field(default_factory=utc_now)
    fingerprint_profile: FingerprintProfile
    jitter_disclosed_ms: int = Field(
        0,
        ge=0,
        description="Actual dispatch jitter applied to this request context.",
    )


class TargetRequest(BaseModel):
    """A concrete target request for one country/region sample."""

    target_url: str = Field(..., min_length=1)
    task_id: str | None = Field(
        None,
        description="Optional Coordinator-issued task ID for traceable worker execution.",
    )
    experiment_id: str | None = Field(
        None,
        description="Optional experiment ID; when present it must match request_context.",
    )
    sample_index: int = Field(
        0,
        ge=0,
        description="Repeated-sampling index within the experiment country group.",
    )
    target_country: str = Field(
        ...,
        min_length=2,
        max_length=2,
        description="ISO-3166 alpha-2 country code targeted by this sample.",
    )
    target_region: str | None = Field(
        None,
        description="Optional region label when country alone is not specific enough.",
    )
    target_postal_code: str | None = Field(
        None,
        description="Optional ZIP/postal code requested by the Coordinator.",
    )
    audit_group_key: str | None = Field(
        None,
        description="Stable grouping key for stats when country alone is insufficient.",
    )
    target_room_title: str | None = Field(
        None,
        description=(
            "Optional Coordinator-issued same-offer room title used only for "
            "target-block visual QA/crop generation."
        ),
    )
    jitter_offset_ms: int = Field(
        0,
        ge=0,
        description="Dispatch-only jitter offset in milliseconds.",
    )
    request_context: CanonicalRequestContext | None = Field(
        None,
        description="Coordinator-issued canonical fingerprint and trace context.",
    )

    @field_validator("target_country")
    @classmethod
    def normalize_target_country(cls, value: str) -> str:
        """Normalize target country without guessing alternate geography."""

        return value.strip().upper()

    @field_validator("target_room_title")
    @classmethod
    def normalize_target_room_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

    @field_validator("target_region", "target_postal_code", "audit_group_key")
    @classmethod
    def normalize_optional_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "_".join(value.strip().split())
        return cleaned or None


class WorkerSampleTask(BaseModel):
    """A stateless unit of work assigned to a Worker by Coordinator."""

    task_id: str = Field(..., min_length=1)
    experiment_id: str = Field(..., min_length=1)
    country: str = Field(..., min_length=2, max_length=2)
    target_region: str | None = None
    target_postal_code: str | None = None
    audit_group_key: str | None = None
    sample_index: int = Field(..., ge=0)
    target_url: str = Field(..., min_length=1)
    request_context: CanonicalRequestContext
    scheduled_at: datetime = Field(default_factory=utc_now)

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        """Normalize the target country code."""

        return value.strip().upper()
