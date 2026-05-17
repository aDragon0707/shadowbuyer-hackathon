"""Extraction contracts for reviewer output.

Extraction must remain traceable to stored capture evidence. Null is preferred
over guessing when a value is not explicitly supported by the captured page.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from shadowbuyer.models.capture import DOMSubtreeHashes


SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


class PriceEvidence(BaseModel):
    """Structured price evidence extracted from captured artifacts."""

    raw_text: str | None = None
    currency: str | None = Field(
        None,
        description="Currency token as captured, e.g. S$, US$, USD, or $.",
    )
    amount: float | None = Field(
        None,
        ge=0,
        description="Backward-compatible raw numeric price.",
    )
    raw_currency: str | None = Field(
        None,
        description="Normalized ISO currency code from captured evidence.",
    )
    raw_price: float | None = Field(None, ge=0)
    normalized_usd_price: float | None = Field(
        None,
        ge=0,
        description="FX-normalized USD price used for statistical testing.",
    )
    per_night: bool | None = None
    price_basis: str | None = Field(
        None,
        description="Captured basis such as total_stay or per_night; null when unclear.",
    )
    taxes_included: bool | None = None
    taxes_fees_texts: list[str] = Field(default_factory=list)
    included_mandatory_fees_raw: float | None = Field(
        None,
        ge=0,
        description=(
            "Visible mandatory taxes/fees already included in displayed price, "
            "in native currency. Null when not explicitly captured."
        ),
    )
    included_mandatory_fees_usd: float | None = Field(None, ge=0)
    excluded_mandatory_fees_raw: float | None = Field(
        None,
        ge=0,
        description="Visible excluded mandatory taxes/fees in native currency.",
    )
    excluded_mandatory_fees_usd: float | None = Field(None, ge=0)
    gross_price_raw_estimate: float | None = Field(
        None,
        ge=0,
        description=(
            "Displayed raw price plus visible excluded mandatory taxes/fees. "
            "Estimate only when percentage taxes are present."
        ),
    )
    gross_price_usd_estimate: float | None = Field(None, ge=0)
    tax_fee_adjustment_note: str | None = None
    base_price_raw_estimate: float | None = Field(
        None,
        ge=0,
        description=(
            "Tax/fee-stripped base-rate estimate in native currency. Null is "
            "kept when included taxes/fees are visible but not quantifiable."
        ),
    )
    base_price_usd_estimate: float | None = Field(None, ge=0)
    base_price_adjustment_note: str | None = None

    @field_validator("raw_currency")
    @classmethod
    def normalize_raw_currency(cls, value: str | None) -> str | None:
        """Normalize explicit currency codes without filling missing evidence."""

        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class ConditionsEvidence(BaseModel):
    """Structured non-price conditions visible to the user."""

    cancellation_policy: str | None = None
    condition_texts: list[str] = Field(default_factory=list)
    prepayment_required: bool | None = None
    breakfast_included: bool | None = None
    promotion_label: str | None = None
    promotion_texts: list[str] = Field(default_factory=list)


class OfferBlockEvidence(BaseModel):
    """Matched same-offer block metadata for target-room extraction."""

    target_room_title: str | None = Field(
        None,
        description="Room title requested by the experiment design.",
    )
    matched_room_title: str | None = Field(
        None,
        description="Visible room title text found inside the matched block.",
    )
    offer_block_text: str | None = Field(
        None,
        description="Visible text from the matched offer block, if found.",
    )
    offer_block_sha256: str | None = Field(
        None,
        description="SHA-256 of the matched offer block HTML.",
    )
    match_status: str = Field(
        "not_requested",
        description=(
            "not_requested, matched, target_room_not_found, or "
            "target_offer_block_not_found; not_evaluated is used when clean "
            "evidence gating failed before target matching."
        ),
    )
    match_strategy: str | None = None

    @field_validator("offer_block_sha256")
    @classmethod
    def validate_offer_block_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not SHA256_RE.fullmatch(value):
            raise ValueError("value must be a 64-character SHA-256 hex digest")
        return value.lower()


class ExtractedData(BaseModel):
    """Material offer fields extracted from one captured snapshot."""

    price: PriceEvidence = Field(default_factory=PriceEvidence)
    conditions: ConditionsEvidence = Field(default_factory=ConditionsEvidence)
    room_title: str | None = None
    offer_block: OfferBlockEvidence = Field(default_factory=OfferBlockEvidence)


class ExtractionResult(BaseModel):
    """Traceable extraction result for one persisted capture."""

    extraction_id: str = Field(..., min_length=1)
    capture_id: str = Field(..., min_length=1)
    experiment_id: str = Field(..., min_length=1)
    proxy_country: str = Field(
        ...,
        min_length=2,
        max_length=2,
        description="Proxy country used for this sample; primary stats grouping key.",
    )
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
    price_value: float | None = Field(
        None,
        ge=0,
        description="Backward-compatible raw numeric price.",
    )
    currency: str | None = Field(
        None,
        description="Currency code or symbol as captured.",
    )
    raw_currency: str | None = Field(
        None,
        description="Normalized ISO currency code, e.g. SGD or USD.",
    )
    raw_price: float | None = Field(
        None,
        ge=0,
        description="Native display price before FX normalization.",
    )
    normalized_usd_price: float | None = Field(
        None,
        ge=0,
        description="FX-normalized USD price used by statistical tests.",
    )
    price_raw_text: str | None = None
    price_basis: str | None = Field(
        None,
        description="Captured price basis such as total_stay or per_night.",
    )
    taxes_included: bool | None = None
    taxes_fees_texts: list[str] = Field(default_factory=list)
    included_mandatory_fees_raw: float | None = Field(None, ge=0)
    included_mandatory_fees_usd: float | None = Field(None, ge=0)
    excluded_mandatory_fees_raw: float | None = Field(None, ge=0)
    excluded_mandatory_fees_usd: float | None = Field(None, ge=0)
    gross_price_raw_estimate: float | None = Field(None, ge=0)
    gross_price_usd_estimate: float | None = Field(None, ge=0)
    tax_fee_adjustment_note: str | None = None
    base_price_raw_estimate: float | None = Field(None, ge=0)
    base_price_usd_estimate: float | None = Field(None, ge=0)
    base_price_adjustment_note: str | None = None
    cancellation_policy: str | None = None
    breakfast_included: bool | None = None
    condition_texts: list[str] = Field(default_factory=list)
    promotion_label: str | None = None
    promotion_texts: list[str] = Field(default_factory=list)
    room_title: str | None = None
    target_room_title: str | None = None
    matched_room_title: str | None = None
    offer_block_text: str | None = None
    offer_block_sha256: str | None = None
    offer_block_match_status: str = "not_requested"
    offer_block_match_strategy: str | None = None
    extracted_data: ExtractedData | None = Field(
        None,
        description="Nested extracted offer fields for GraphRAG consumers.",
    )
    source_hash: str = Field(
        ...,
        description="Hash of the evidence-bearing source used for extraction.",
    )
    source_hash_kind: str = Field(
        "dom_composite_sha256",
        description="Hash namespace, e.g. dom_composite_sha256 or html_sha256.",
    )
    content_hash: str | None = Field(
        None,
        description="Original capture lineage digest binding HTML and screenshot hashes.",
    )
    html_sha256: str | None = None
    screenshot_sha256: str | None = None
    screenshot_path: Path | None = None
    target_block_screenshot_path: Path | None = None
    target_block_screenshot_sha256: str | None = None
    dom_subtree_hashes: DOMSubtreeHashes = Field(default_factory=DOMSubtreeHashes)
    extracted_at: datetime = Field(default_factory=utc_now)
    extraction_note: str | None = None

    @field_validator("proxy_country")
    @classmethod
    def normalize_proxy_country(cls, value: str) -> str:
        """Normalize country code for reviewer grouping."""

        return value.strip().upper()

    @field_validator("raw_currency")
    @classmethod
    def normalize_raw_currency(cls, value: str | None) -> str | None:
        """Normalize explicit currency codes without inventing missing values."""

        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None

    @field_validator("target_region", "target_postal_code", "audit_group_key")
    @classmethod
    def normalize_optional_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "_".join(value.strip().split())
        return cleaned or None

    @field_validator(
        "source_hash",
        "content_hash",
        "html_sha256",
        "screenshot_sha256",
        "target_block_screenshot_sha256",
        "offer_block_sha256",
    )
    @classmethod
    def validate_optional_sha256(cls, value: str | None) -> str | None:
        """Validate SHA-256 fields when present."""

        if value is None:
            return None
        if not SHA256_RE.fullmatch(value):
            raise ValueError("value must be a 64-character SHA-256 hex digest")
        return value.lower()


class OfferObservation(BaseModel):
    """LLM or rule extracted offer observation from one capture."""

    observation_id: str
    capture_id: str
    experiment_id: str
    country: str
    sample_index: int

    # Visual anchor carried forward from CaptureResult/RawCapture.
    screenshot_path: Path
    screenshot_sha256: str

    # Extracted fields. Null is preferable to unsupported inference.
    price: PriceEvidence = Field(default_factory=PriceEvidence)
    conditions: ConditionsEvidence = Field(default_factory=ConditionsEvidence)
    room_title: str | None = None
    listing_url: str | None = None

    # Provenance.
    dom_composite_hash: str | None = None
    source_hash: str | None = None
    llm_used: bool = False
    llm_model: str | None = None
    extraction_note: str | None = None

    extracted_at: datetime
