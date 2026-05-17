"""Pydantic contracts for the downstream Neo4j lineage graph.

These models mirror the first-phase audit contracts without becoming part of
the capture fast path. The intended graph shape is:

Experiment -> Capture -> Observation/Extraction -> Price
Experiment -> Report
Experiment -> Manifest
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from shadowbuyer.models.capture import CaptureResult, RawCapture
from shadowbuyer.models.experiment import ExperimentConfig
from shadowbuyer.models.extraction import ExtractionResult, OfferObservation
from shadowbuyer.models.report import DisparityReport


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _enum_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    return value


class NodeLabel(str, Enum):
    """Neo4j node labels used by the lineage consumer."""

    EXPERIMENT = "Experiment"
    CAPTURE = "Capture"
    OBSERVATION = "Observation"
    EXTRACTION = "Extraction"
    SNAPSHOT = "Snapshot"
    PRICE = "Price"
    PROMOTION = "Promotion"
    CONDITION = "Condition"
    REPORT = "Report"
    MANIFEST = "Manifest"


class RelationshipType(str, Enum):
    """Neo4j relationship types used by the lineage consumer."""

    HAS_CAPTURE = "HAS_CAPTURE"
    HAS_OBSERVATION = "HAS_OBSERVATION"
    HAS_EXTRACTION = "HAS_EXTRACTION"
    HAS_SNAPSHOT = "HAS_SNAPSHOT"
    HAS_PRICE = "HAS_PRICE"
    HAS_PROMOTION = "HAS_PROMOTION"
    HAS_CONDITION = "HAS_CONDITION"
    OBSERVED_PRICE = "OBSERVED_PRICE"
    HAS_REPORT = "HAS_REPORT"
    HAS_MANIFEST = "HAS_MANIFEST"


class Neo4jRelationship(BaseModel):
    """Declarative relationship pattern for documentation and tests."""

    start_label: NodeLabel
    start_key: str
    relationship_type: RelationshipType
    end_label: NodeLabel
    end_key: str


class ExperimentNode(BaseModel):
    experiment_id: str
    created_at: datetime = Field(default_factory=_utc_now)
    countries: list[str] = Field(default_factory=list)
    n_repetitions: int = Field(0, ge=0)
    sampling_window_seconds: int = Field(0, ge=0)
    fingerprint_controlled: bool = True
    jitter_disclosed: bool = True
    repeated_sampling_used: bool = True
    study_phase: str | None = None
    time_window_label: str | None = None
    longitudinal_anchor_experiment_id: str | None = None
    regulatory_context_records: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("countries")
    @classmethod
    def normalize_countries(cls, countries: list[str]) -> list[str]:
        return [country.strip().upper() for country in countries if country.strip()]

    @classmethod
    def from_experiment_config(cls, config: ExperimentConfig) -> "ExperimentNode":
        return cls(
            experiment_id=config.experiment_id,
            countries=config.countries,
            n_repetitions=config.repetitions_per_country,
            sampling_window_seconds=config.sampling_window_seconds,
            fingerprint_controlled=True,
            jitter_disclosed=config.jitter_policy.enabled,
            repeated_sampling_used=config.repetitions_per_country > 1,
            study_phase=config.study_design.study_phase,
            time_window_label=config.study_design.time_window_label,
            longitudinal_anchor_experiment_id=(
                config.study_design.longitudinal_anchor_experiment_id
            ),
            regulatory_context_records=[
                record.model_dump(mode="json")
                for record in config.regulatory_context_records
            ],
        )

    @classmethod
    def from_report(cls, report: DisparityReport) -> "ExperimentNode":
        return cls(
            experiment_id=report.experiment_id,
            created_at=report.generated_at,
            countries=report.countries,
            n_repetitions=report.n_total_samples,
            fingerprint_controlled=report.fingerprint_controlled,
            jitter_disclosed=report.jitter_disclosed,
            repeated_sampling_used=report.repeated_sampling_used,
            study_phase=report.study_design.study_phase,
            time_window_label=report.study_design.time_window_label,
            longitudinal_anchor_experiment_id=(
                report.study_design.longitudinal_anchor_experiment_id
            ),
            regulatory_context_records=[
                record.model_dump(mode="json")
                for record in report.regulatory_context_records
            ],
        )


class CaptureNode(BaseModel):
    capture_id: str
    experiment_id: str
    country: str
    target_region: str | None = None
    target_postal_code: str | None = None
    audit_group_key: str | None = None
    sample_index: int = Field(..., ge=0)
    status: str
    html_path: str | None = None
    html_sha256: str | None = None
    screenshot_path: str | None = None
    screenshot_sha256: str | None = None
    target_block_screenshot_path: str | None = None
    target_block_screenshot_sha256: str | None = None
    dom_composite_hash: str | None = None
    trace_id: str | None = None
    fetched_at: datetime | None = None
    response_time_ms: int | None = None
    http_status_code: int | None = None
    dispatch_jitter_ms: int | None = None
    clean_evidence: bool = False

    @field_validator("country")
    @classmethod
    def normalize_country(cls, country: str) -> str:
        return country.strip().upper()

    @classmethod
    def from_raw_capture(cls, capture: RawCapture) -> "CaptureNode":
        return cls(
            capture_id=capture.capture_id,
            experiment_id=capture.experiment_id,
            country=capture.country,
            target_region=capture.target_region,
            target_postal_code=capture.target_postal_code,
            audit_group_key=capture.audit_group_key,
            sample_index=capture.sample_index,
            status=_enum_value(capture.status),
            html_path=str(capture.html_path) if capture.html_path else None,
            html_sha256=capture.html_sha256,
            screenshot_path=str(capture.screenshot_path),
            screenshot_sha256=capture.screenshot_sha256,
            target_block_screenshot_path=(
                str(capture.target_block_screenshot_path)
                if capture.target_block_screenshot_path
                else None
            ),
            target_block_screenshot_sha256=capture.target_block_screenshot_sha256,
            dom_composite_hash=capture.dom_subtree_hashes.composite,
            trace_id=capture.trace_id,
            fetched_at=capture.fetched_at,
            response_time_ms=capture.response_time_ms,
            http_status_code=capture.http_status_code,
            dispatch_jitter_ms=capture.dispatch_jitter_ms,
            clean_evidence=_enum_value(capture.status) == "success"
            and bool(capture.html_sha256)
            and bool(capture.screenshot_sha256),
        )

    @classmethod
    def from_capture_result(cls, capture: CaptureResult) -> "CaptureNode":
        return cls(
            capture_id=capture.capture_id,
            experiment_id=capture.experiment_id,
            country=capture.country,
            target_region=capture.target_region,
            target_postal_code=capture.target_postal_code,
            audit_group_key=capture.audit_group_key,
            sample_index=capture.sample_index,
            status=_enum_value(capture.status),
            html_path=str(capture.html_path),
            html_sha256=capture.html_sha256,
            screenshot_path=str(capture.screenshot_path),
            screenshot_sha256=capture.screenshot_sha256,
            target_block_screenshot_path=(
                str(capture.target_block_screenshot_path)
                if capture.target_block_screenshot_path
                else None
            ),
            target_block_screenshot_sha256=capture.target_block_screenshot_sha256,
            dom_composite_hash=capture.dom_subtree_hashes.composite,
            trace_id=capture.trace_id,
            fetched_at=capture.captured_at,
            clean_evidence=True,
        )


class ObservationNode(BaseModel):
    observation_id: str
    capture_id: str
    experiment_id: str
    country: str | None = None
    sample_index: int | None = None
    price_amount: float | None = None
    currency: str | None = None
    raw_currency: str | None = None
    raw_price: float | None = None
    normalized_usd_price: float | None = None
    included_mandatory_fees_raw: float | None = None
    included_mandatory_fees_usd: float | None = None
    excluded_mandatory_fees_raw: float | None = None
    excluded_mandatory_fees_usd: float | None = None
    gross_price_raw_estimate: float | None = None
    gross_price_usd_estimate: float | None = None
    base_price_raw_estimate: float | None = None
    base_price_usd_estimate: float | None = None
    promotion_label: str | None = None
    promotion_texts: list[str] = Field(default_factory=list)
    cancellation_policy: str | None = None
    condition_texts: list[str] = Field(default_factory=list)
    room_title: str | None = None
    source_hash: str | None = None
    screenshot_path: str | None = None
    screenshot_sha256: str | None = None
    llm_used: bool = False
    llm_model: str | None = None
    extracted_at: datetime

    @classmethod
    def from_offer_observation(cls, observation: OfferObservation) -> "ObservationNode":
        return cls(
            observation_id=observation.observation_id,
            capture_id=observation.capture_id,
            experiment_id=observation.experiment_id,
            country=observation.country,
            sample_index=observation.sample_index,
            price_amount=observation.price.amount,
            currency=observation.price.currency,
            raw_currency=observation.price.raw_currency,
            raw_price=observation.price.raw_price,
            normalized_usd_price=observation.price.normalized_usd_price,
            included_mandatory_fees_raw=observation.price.included_mandatory_fees_raw,
            included_mandatory_fees_usd=observation.price.included_mandatory_fees_usd,
            excluded_mandatory_fees_raw=observation.price.excluded_mandatory_fees_raw,
            excluded_mandatory_fees_usd=observation.price.excluded_mandatory_fees_usd,
            gross_price_raw_estimate=observation.price.gross_price_raw_estimate,
            gross_price_usd_estimate=observation.price.gross_price_usd_estimate,
            base_price_raw_estimate=observation.price.base_price_raw_estimate,
            base_price_usd_estimate=observation.price.base_price_usd_estimate,
            promotion_label=observation.conditions.promotion_label,
            promotion_texts=observation.conditions.promotion_texts,
            cancellation_policy=observation.conditions.cancellation_policy,
            condition_texts=observation.conditions.condition_texts,
            room_title=observation.room_title,
            source_hash=observation.source_hash or observation.dom_composite_hash,
            screenshot_path=str(observation.screenshot_path),
            screenshot_sha256=observation.screenshot_sha256,
            llm_used=observation.llm_used,
            llm_model=observation.llm_model,
            extracted_at=observation.extracted_at,
        )


class ExtractionNode(BaseModel):
    extraction_id: str
    capture_id: str
    experiment_id: str
    target_region: str | None = None
    target_postal_code: str | None = None
    audit_group_key: str | None = None
    price_value: float | None = None
    currency: str | None = None
    raw_currency: str | None = None
    raw_price: float | None = None
    normalized_usd_price: float | None = None
    price_raw_text: str | None = None
    price_basis: str | None = None
    taxes_included: bool | None = None
    taxes_fees_texts: list[str] = Field(default_factory=list)
    included_mandatory_fees_raw: float | None = None
    included_mandatory_fees_usd: float | None = None
    excluded_mandatory_fees_raw: float | None = None
    excluded_mandatory_fees_usd: float | None = None
    gross_price_raw_estimate: float | None = None
    gross_price_usd_estimate: float | None = None
    tax_fee_adjustment_note: str | None = None
    base_price_raw_estimate: float | None = None
    base_price_usd_estimate: float | None = None
    base_price_adjustment_note: str | None = None
    breakfast_included: bool | None = None
    promotion_label: str | None = None
    promotion_texts: list[str] = Field(default_factory=list)
    cancellation_policy: str | None = None
    condition_texts: list[str] = Field(default_factory=list)
    room_title: str | None = None
    target_room_title: str | None = None
    matched_room_title: str | None = None
    offer_block_sha256: str | None = None
    offer_block_match_status: str | None = None
    offer_block_match_strategy: str | None = None
    source_hash: str
    source_hash_kind: str
    html_sha256: str | None = None
    screenshot_sha256: str | None = None
    screenshot_path: str | None = None
    target_block_screenshot_path: str | None = None
    target_block_screenshot_sha256: str | None = None
    extracted_at: datetime

    @classmethod
    def from_extraction_result(cls, extraction: ExtractionResult) -> "ExtractionNode":
        return cls(
            extraction_id=extraction.extraction_id,
            capture_id=extraction.capture_id,
            experiment_id=extraction.experiment_id,
            target_region=extraction.target_region,
            target_postal_code=extraction.target_postal_code,
            audit_group_key=extraction.audit_group_key,
            price_value=extraction.price_value,
            currency=extraction.currency,
            raw_currency=extraction.raw_currency,
            raw_price=extraction.raw_price,
            normalized_usd_price=extraction.normalized_usd_price,
            price_raw_text=extraction.price_raw_text,
            price_basis=extraction.price_basis,
            taxes_included=extraction.taxes_included,
            taxes_fees_texts=extraction.taxes_fees_texts,
            included_mandatory_fees_raw=extraction.included_mandatory_fees_raw,
            included_mandatory_fees_usd=extraction.included_mandatory_fees_usd,
            excluded_mandatory_fees_raw=extraction.excluded_mandatory_fees_raw,
            excluded_mandatory_fees_usd=extraction.excluded_mandatory_fees_usd,
            gross_price_raw_estimate=extraction.gross_price_raw_estimate,
            gross_price_usd_estimate=extraction.gross_price_usd_estimate,
            tax_fee_adjustment_note=extraction.tax_fee_adjustment_note,
            base_price_raw_estimate=extraction.base_price_raw_estimate,
            base_price_usd_estimate=extraction.base_price_usd_estimate,
            base_price_adjustment_note=extraction.base_price_adjustment_note,
            breakfast_included=extraction.breakfast_included,
            promotion_label=extraction.promotion_label,
            promotion_texts=extraction.promotion_texts,
            cancellation_policy=extraction.cancellation_policy,
            condition_texts=extraction.condition_texts,
            room_title=extraction.room_title,
            target_room_title=extraction.target_room_title,
            matched_room_title=extraction.matched_room_title,
            offer_block_sha256=extraction.offer_block_sha256,
            offer_block_match_status=extraction.offer_block_match_status,
            offer_block_match_strategy=extraction.offer_block_match_strategy,
            source_hash=extraction.source_hash,
            source_hash_kind=extraction.source_hash_kind,
            html_sha256=extraction.html_sha256,
            screenshot_sha256=extraction.screenshot_sha256,
            screenshot_path=str(extraction.screenshot_path)
            if extraction.screenshot_path
            else None,
            target_block_screenshot_path=str(extraction.target_block_screenshot_path)
            if extraction.target_block_screenshot_path
            else None,
            target_block_screenshot_sha256=extraction.target_block_screenshot_sha256,
            extracted_at=extraction.extracted_at,
        )


class PriceNode(BaseModel):
    price_id: str
    parent_id: str
    capture_id: str
    experiment_id: str
    amount: float | None = None
    currency: str | None = None
    raw_currency: str | None = None
    raw_price: float | None = None
    normalized_usd_price: float | None = None
    included_mandatory_fees_raw: float | None = None
    included_mandatory_fees_usd: float | None = None
    excluded_mandatory_fees_raw: float | None = None
    excluded_mandatory_fees_usd: float | None = None
    gross_price_raw_estimate: float | None = None
    gross_price_usd_estimate: float | None = None
    base_price_raw_estimate: float | None = None
    base_price_usd_estimate: float | None = None
    raw_text: str | None = None
    taxes_included: bool | None = None
    source_hash: str | None = None

    @classmethod
    def from_observation_node(cls, observation: ObservationNode) -> "PriceNode":
        return cls(
            price_id=f"price:{observation.observation_id}",
            parent_id=observation.observation_id,
            capture_id=observation.capture_id,
            experiment_id=observation.experiment_id,
            amount=observation.price_amount,
            currency=observation.currency,
            raw_currency=observation.raw_currency,
            raw_price=observation.raw_price,
            normalized_usd_price=observation.normalized_usd_price,
            included_mandatory_fees_raw=observation.included_mandatory_fees_raw,
            included_mandatory_fees_usd=observation.included_mandatory_fees_usd,
            excluded_mandatory_fees_raw=observation.excluded_mandatory_fees_raw,
            excluded_mandatory_fees_usd=observation.excluded_mandatory_fees_usd,
            gross_price_raw_estimate=observation.gross_price_raw_estimate,
            gross_price_usd_estimate=observation.gross_price_usd_estimate,
            base_price_raw_estimate=observation.base_price_raw_estimate,
            base_price_usd_estimate=observation.base_price_usd_estimate,
            raw_text=None,
            taxes_included=None,
            source_hash=observation.source_hash,
        )

    @classmethod
    def from_extraction_node(cls, extraction: ExtractionNode) -> "PriceNode":
        return cls(
            price_id=f"price:{extraction.extraction_id}",
            parent_id=extraction.extraction_id,
            capture_id=extraction.capture_id,
            experiment_id=extraction.experiment_id,
            amount=extraction.price_value,
            currency=extraction.currency,
            raw_currency=extraction.raw_currency,
            raw_price=extraction.raw_price,
            normalized_usd_price=extraction.normalized_usd_price,
            included_mandatory_fees_raw=extraction.included_mandatory_fees_raw,
            included_mandatory_fees_usd=extraction.included_mandatory_fees_usd,
            excluded_mandatory_fees_raw=extraction.excluded_mandatory_fees_raw,
            excluded_mandatory_fees_usd=extraction.excluded_mandatory_fees_usd,
            gross_price_raw_estimate=extraction.gross_price_raw_estimate,
            gross_price_usd_estimate=extraction.gross_price_usd_estimate,
            base_price_raw_estimate=extraction.base_price_raw_estimate,
            base_price_usd_estimate=extraction.base_price_usd_estimate,
            raw_text=extraction.price_raw_text,
            taxes_included=extraction.taxes_included,
            source_hash=extraction.source_hash,
        )


class ReportNode(BaseModel):
    report_id: str
    experiment_id: str
    generated_at: datetime
    labels: list[str] = Field(default_factory=list)
    report_sha256: str | None = None
    manifest_path: str | None = None
    manifest_sha256: str | None = None
    repeated_sampling_used: bool = True
    fingerprint_controlled: bool = True
    study_phase: str | None = None
    time_window_label: str | None = None
    regulatory_context_records: list[dict[str, Any]] = Field(default_factory=list)

    @classmethod
    def from_report(cls, report: DisparityReport) -> "ReportNode":
        return cls(
            report_id=report.report_id,
            experiment_id=report.experiment_id,
            generated_at=report.generated_at,
            labels=[_enum_value(label) for label in report.labels],
            report_sha256=report.report_sha256,
            manifest_path=str(report.evidence_manifest_path)
            if report.evidence_manifest_path
            else None,
            manifest_sha256=report.evidence_manifest_sha256,
            repeated_sampling_used=report.repeated_sampling_used,
            fingerprint_controlled=report.fingerprint_controlled,
            study_phase=report.study_design.study_phase,
            time_window_label=report.study_design.time_window_label,
            regulatory_context_records=[
                record.model_dump(mode="json")
                for record in report.regulatory_context_records
            ],
        )


class ManifestNode(BaseModel):
    manifest_id: str
    experiment_id: str
    manifest_path: str
    manifest_sha256: str
    generated_at: datetime = Field(default_factory=_utc_now)

    @classmethod
    def from_path(
        cls,
        experiment_id: str,
        manifest_path: Path,
        manifest_sha256: str,
    ) -> "ManifestNode":
        return cls(
            manifest_id=f"manifest:{experiment_id}:{manifest_sha256[:12]}",
            experiment_id=experiment_id,
            manifest_path=str(manifest_path),
            manifest_sha256=manifest_sha256,
        )


LINEAGE_RELATIONSHIPS: tuple[Neo4jRelationship, ...] = (
    Neo4jRelationship(
        start_label=NodeLabel.EXPERIMENT,
        start_key="experiment_id",
        relationship_type=RelationshipType.HAS_CAPTURE,
        end_label=NodeLabel.CAPTURE,
        end_key="capture_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.CAPTURE,
        start_key="capture_id",
        relationship_type=RelationshipType.HAS_SNAPSHOT,
        end_label=NodeLabel.SNAPSHOT,
        end_key="snapshot_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.SNAPSHOT,
        start_key="snapshot_id",
        relationship_type=RelationshipType.HAS_PRICE,
        end_label=NodeLabel.PRICE,
        end_key="price_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.SNAPSHOT,
        start_key="snapshot_id",
        relationship_type=RelationshipType.HAS_PROMOTION,
        end_label=NodeLabel.PROMOTION,
        end_key="text",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.SNAPSHOT,
        start_key="snapshot_id",
        relationship_type=RelationshipType.HAS_CONDITION,
        end_label=NodeLabel.CONDITION,
        end_key="text",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.CAPTURE,
        start_key="capture_id",
        relationship_type=RelationshipType.HAS_OBSERVATION,
        end_label=NodeLabel.OBSERVATION,
        end_key="observation_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.CAPTURE,
        start_key="capture_id",
        relationship_type=RelationshipType.HAS_EXTRACTION,
        end_label=NodeLabel.EXTRACTION,
        end_key="extraction_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.OBSERVATION,
        start_key="observation_id",
        relationship_type=RelationshipType.OBSERVED_PRICE,
        end_label=NodeLabel.PRICE,
        end_key="price_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.EXPERIMENT,
        start_key="experiment_id",
        relationship_type=RelationshipType.HAS_REPORT,
        end_label=NodeLabel.REPORT,
        end_key="report_id",
    ),
    Neo4jRelationship(
        start_label=NodeLabel.EXPERIMENT,
        start_key="experiment_id",
        relationship_type=RelationshipType.HAS_MANIFEST,
        end_label=NodeLabel.MANIFEST,
        end_key="manifest_id",
    ),
)
