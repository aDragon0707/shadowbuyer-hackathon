"""Capture evidence contracts.

CaptureResult is the persisted evidence contract. RawCapture is retained for
the current skeleton's in-memory worker output before storage attaches final
HTML paths. Both keep screenshot evidence first-class.
"""

from __future__ import annotations

import re
import hashlib
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, field_validator, model_validator


SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


def compute_content_hash(html_sha256: str, screenshot_sha256: str) -> str:
    """Bind HTML and screenshot artifact hashes into one lineage digest."""

    payload = (
        f"html_sha256={html_sha256.lower()}\n"
        f"screenshot_sha256={screenshot_sha256.lower()}\n"
    ).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


class CaptureStatus(str, Enum):
    """Lifecycle status for a capture attempt."""

    SUCCESS = "success"
    FETCH_ERROR = "fetch_error"
    RENDER_ERROR = "render_error"
    TIMEOUT = "timeout"
    BLOCKED = "blocked"


class DOMSubtreeHashes(BaseModel):
    """Structural hashes of evidence-bearing DOM subtrees.

    These hashes are targeted to material page areas and are not a naive
    whole-document text hash.
    """

    offer_block: str | None = Field(
        None,
        description=(
            "SHA-256 of the matched target offer block when extraction is "
            "gated to a specific room/rate block."
        ),
    )
    price_block: str | None = None
    room_title_block: str | None = None
    conditions_block: str | None = None
    taxes_fees_block: str | None = None
    promotion_block: str | None = None
    composite: str | None = Field(
        None,
        description="SHA-256 over the sorted non-null subtree hashes.",
    )


class CaptureAttemptMetadata(BaseModel):
    """Per-attempt fetch/render metadata retained across retries."""

    attempt_index: int = Field(..., ge=1)
    phase: str = Field(..., min_length=1)
    status: str = Field(..., min_length=1)
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    response_time_ms: int | None = Field(None, ge=0)
    http_status_code: int | None = None
    error_type: str | None = None
    error_detail: str | None = None
    backoff_seconds: float = Field(
        0.0,
        ge=0,
        description="Backoff applied after this failed attempt before retrying.",
    )


class CaptureResult(BaseModel):
    """Persisted visual-plus-HTML evidence record for one sample."""

    capture_id: str = Field(..., min_length=1)
    experiment_id: str = Field(..., min_length=1)
    country: str = Field(..., min_length=2, max_length=2)
    target_region: str | None = Field(
        None,
        description="Coordinator-issued region/segment label for the proxy target.",
    )
    target_postal_code: str | None = Field(
        None,
        description="Coordinator-issued ZIP/postal code for local-market audits.",
    )
    audit_group_key: str | None = Field(
        None,
        description="Stats grouping key when country alone is insufficient.",
    )
    sample_index: int = Field(..., ge=0)
    target_url: str = Field(..., min_length=1)
    html_path: Path = Field(..., description="Local path to raw HTML evidence.")
    screenshot_path: Path = Field(
        ...,
        description="Local path to rendered screenshot visual anchor.",
    )
    target_block_screenshot_path: Path | None = Field(
        None,
        description=(
            "Optional locator-rendered crop of the matched target offer block for "
            "visual QA. This never replaces the full-page screenshot anchor."
        ),
    )
    html_sha256: str = Field(..., description="SHA-256 of raw HTML bytes.")
    screenshot_sha256: str = Field(..., description="SHA-256 of screenshot bytes.")
    target_block_screenshot_sha256: str | None = Field(
        None,
        description="SHA-256 of target_block_screenshot_path when present.",
    )
    content_hash: str = Field(
        ...,
        description="SHA-256 lineage digest over HTML and screenshot SHA-256 values.",
    )
    dom_subtree_hashes: DOMSubtreeHashes = Field(default_factory=DOMSubtreeHashes)
    headers_sent: dict[str, str] = Field(default_factory=dict)
    trace_id: str = Field(..., min_length=1)
    status: CaptureStatus = CaptureStatus.SUCCESS
    captured_at: datetime = Field(default_factory=utc_now)
    response_time_ms: int | None = None
    http_status_code: int | None = None
    dispatch_jitter_ms: int | None = Field(
        None,
        ge=0,
        description="Dispatch-only jitter applied before the worker request.",
    )
    capture_attempts: list[CaptureAttemptMetadata] = Field(
        default_factory=list,
        description=(
            "Fetch/render attempts made for this sample, including failed "
            "attempts that preceded a retry."
        ),
    )
    manifest_recorded: bool = Field(
        False,
        description="True only after this capture is represented in a manifest.",
    )

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        """Normalize country code for grouping and statistics."""

        return value.strip().upper()

    @field_validator("target_region", "target_postal_code", "audit_group_key")
    @classmethod
    def normalize_optional_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "_".join(value.strip().split())
        return cleaned or None

    @field_validator("html_sha256", "screenshot_sha256", "target_block_screenshot_sha256")
    @classmethod
    def validate_sha256(cls, value: str | None) -> str | None:
        """Require full SHA-256 digests for persisted evidence artifacts."""

        if value is None:
            return None
        if not SHA256_RE.fullmatch(value):
            raise ValueError("value must be a 64-character SHA-256 hex digest")
        return value.lower()

    @model_validator(mode="after")
    def validate_content_hash(self) -> "CaptureResult":
        """Require the lineage digest to match the persisted artifact hashes."""

        expected = compute_content_hash(self.html_sha256, self.screenshot_sha256)
        if self.content_hash.lower() != expected:
            raise ValueError("content_hash must bind html_sha256 and screenshot_sha256")
        self.content_hash = self.content_hash.lower()
        return self


class RawCapture(BaseModel):
    """Atomic Worker output: HTML, screenshot pointer, hashes, and provenance."""

    capture_id: str
    task_id: str
    experiment_id: str
    country: str
    target_region: str | None = None
    target_postal_code: str | None = None
    audit_group_key: str | None = None
    sample_index: int
    target_url: str

    # Evidence artifacts. Raw HTML bytes are preserved until storage writes them.
    html_bytes: bytes = Field(repr=False)
    html_sha256: str
    html_path: Path | None = None
    screenshot_path: Path
    screenshot_sha256: str
    target_block_screenshot_path: Path | None = None
    target_block_screenshot_sha256: str | None = None
    render_failure: bool = False

    # Structural deduplication.
    dom_subtree_hashes: DOMSubtreeHashes = Field(default_factory=DOMSubtreeHashes)

    # Request provenance.
    headers_sent: dict[str, str]
    trace_id: str
    fingerprint_disclosed: bool = True

    # Timing.
    fetched_at: datetime
    render_completed_at: datetime | None = None
    response_time_ms: int

    # Status and failure metadata.
    status: CaptureStatus
    http_status_code: int | None = None
    error_detail: str | None = None
    capture_attempts: list[CaptureAttemptMetadata] = Field(default_factory=list)

    # Methodology disclosure.
    dispatch_jitter_ms: int = 0
