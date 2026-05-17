"""Asynchronous Neo4j lineage loader.

Neo4j is a downstream consumer only. The capture/review fast path should emit
artifacts and return. This loader can be awaited after a run has completed or
scheduled as a background task by an outer supervisor.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, NamedTuple, Sequence

from pydantic import BaseModel

from shadowbuyer.graph.neo4j_models import (
    CaptureNode,
    ExperimentNode,
    ExtractionNode,
    ManifestNode,
    ObservationNode,
    PriceNode,
    ReportNode,
)
from shadowbuyer.models.capture import CaptureResult, RawCapture
from shadowbuyer.models.experiment import ExperimentConfig
from shadowbuyer.models.extraction import ExtractionResult, OfferObservation
from shadowbuyer.models.report import DisparityReport
from shadowbuyer.storage.evidence import sha256_path

logger = logging.getLogger(__name__)


class _UniqueConstraintSpec(NamedTuple):
    name: str
    label: str
    property_name: str


class _IndexSpec(NamedTuple):
    name: str
    label: str
    property_name: str


_UNIQUE_CONSTRAINTS = (
    _UniqueConstraintSpec(
        "booking_experiment_experiment_id_unique",
        "Experiment",
        "experiment_id",
    ),
    _UniqueConstraintSpec(
        "booking_capture_capture_id_unique",
        "Capture",
        "capture_id",
    ),
    _UniqueConstraintSpec(
        "booking_observation_observation_id_unique",
        "Observation",
        "observation_id",
    ),
    _UniqueConstraintSpec(
        "booking_extraction_extraction_id_unique",
        "Extraction",
        "extraction_id",
    ),
    _UniqueConstraintSpec(
        "booking_snapshot_snapshot_id_unique",
        "Snapshot",
        "snapshot_id",
    ),
    _UniqueConstraintSpec("booking_price_price_id_unique", "Price", "price_id"),
    _UniqueConstraintSpec("booking_report_report_id_unique", "Report", "report_id"),
    _UniqueConstraintSpec(
        "booking_manifest_manifest_id_unique",
        "Manifest",
        "manifest_id",
    ),
)
_INDEXES = (
    _IndexSpec("booking_promotion_text_idx", "Promotion", "text"),
    _IndexSpec("booking_condition_text_idx", "Condition", "text"),
    _IndexSpec("booking_promotion_text_sha256_idx", "Promotion", "text_sha256"),
    _IndexSpec("booking_condition_text_sha256_idx", "Condition", "text_sha256"),
)


def _neo4j_props(model: BaseModel, *, exclude: set[str] | None = None) -> dict[str, Any]:
    """Return Neo4j-safe properties from a Pydantic model."""

    raw = model.model_dump(mode="json", exclude=exclude or set(), exclude_none=True)
    return {key: _neo4j_value(value) for key, value in raw.items()}


def _neo4j_value(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): _neo4j_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_neo4j_value(v) for v in value]
    return value


class Neo4jLoader:
    """Load completed evidence artifacts into Neo4j asynchronously."""

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        *,
        database: str = "neo4j",
        enabled: bool = True,
    ) -> None:
        self._uri = uri
        self._user = user
        self._password = password
        self._database = database
        self._enabled = enabled
        self._driver: Any | None = None

    @classmethod
    def from_settings(cls, *, enabled: bool = True) -> "Neo4jLoader":
        """Create a loader from runtime settings.

        This is still a downstream consumer factory; constructing it does not
        connect or put graph writes on the capture fast path.
        """

        from shadowbuyer.config import get_settings

        settings = get_settings()
        return cls(
            settings.neo4j_uri,
            settings.neo4j_user,
            settings.neo4j_password,
            database=settings.neo4j_database,
            enabled=enabled,
        )

    async def __aenter__(self) -> "Neo4jLoader":
        await self.connect()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    async def connect(self) -> None:
        """Create the async driver if Neo4j is configured."""

        if not self._enabled:
            logger.info("Neo4j loader disabled")
            return
        if not self._password:
            logger.info("Neo4j password is empty; graph loading disabled")
            return
        try:
            from neo4j import AsyncGraphDatabase  # type: ignore[import]
        except ImportError:
            logger.warning("neo4j package not installed; graph loading disabled")
            return

        try:
            self._driver = AsyncGraphDatabase.driver(
                self._uri,
                auth=(self._user, self._password),
            )
            await self._driver.verify_connectivity()
            logger.info("Neo4j async driver initialized for %s", self._uri)
        except Exception as exc:
            if self._driver is not None:
                await self._driver.close()
            self._driver = None
            logger.error("Neo4j driver initialization failed: %s", exc)

    async def close(self) -> None:
        if self._driver is not None:
            await self._driver.close()
            self._driver = None

    def schedule_ingest_run(
        self,
        captures: Sequence[RawCapture | CaptureResult],
        observations: Sequence[OfferObservation | ExtractionResult],
        report: DisparityReport,
        *,
        experiment: ExperimentConfig | None = None,
    ) -> asyncio.Task[None]:
        """Schedule run ingestion and return immediately to the caller."""

        task = asyncio.create_task(
            self.ingest_run(
                captures,
                observations,
                report,
                experiment=experiment,
            ),
            name=f"neo4j-ingest-run-{report.experiment_id}",
        )
        task.add_done_callback(_log_task_failure)
        return task

    def schedule_ingest_manifest(self, manifest_path: Path) -> asyncio.Task[None]:
        """Schedule manifest ingestion and return immediately to the caller."""

        task = asyncio.create_task(
            self.ingest_manifest(manifest_path),
            name=f"neo4j-ingest-manifest-{manifest_path.name}",
        )
        task.add_done_callback(_log_task_failure)
        return task

    async def ensure_constraints(self) -> None:
        """Create idempotent graph schema for lineage and GraphRAG nodes."""

        for spec in _UNIQUE_CONSTRAINTS:
            await self._ensure_unique_constraint(spec)
        for spec in _INDEXES:
            await self._ensure_index(spec)

    async def load_experiment(self, node: ExperimentNode) -> None:
        cypher = (
            "MERGE (e:Experiment {experiment_id: $experiment_id}) "
            "SET e += $props"
        )
        await self._run(
            cypher,
            experiment_id=node.experiment_id,
            props=_neo4j_props(node, exclude={"experiment_id"}),
        )

    async def load_capture(self, node: CaptureNode) -> None:
        cypher = (
            "MERGE (e:Experiment {experiment_id: $experiment_id}) "
            "MERGE (c:Capture {capture_id: $capture_id}) "
            "SET c += $props "
            "MERGE (e)-[:HAS_CAPTURE]->(c)"
        )
        await self._run(
            cypher,
            experiment_id=node.experiment_id,
            capture_id=node.capture_id,
            props=_neo4j_props(node, exclude={"experiment_id", "capture_id"}),
        )

    async def load_observation(self, node: ObservationNode) -> None:
        cypher = (
            "MERGE (c:Capture {capture_id: $capture_id}) "
            "MERGE (o:Observation {observation_id: $observation_id}) "
            "SET o += $props "
            "MERGE (c)-[:HAS_OBSERVATION]->(o)"
        )
        await self._run(
            cypher,
            capture_id=node.capture_id,
            observation_id=node.observation_id,
            props=_neo4j_props(node, exclude={"capture_id", "observation_id"}),
        )
        if _has_price_fields(
            node.price_amount,
            node.currency,
            node.raw_price,
            node.raw_currency,
            node.normalized_usd_price,
        ):
            await self.load_observation_price(PriceNode.from_observation_node(node))
        await self.load_observation_snapshot_evidence(node)

    async def load_extraction(self, node: ExtractionNode) -> None:
        cypher = (
            "MERGE (c:Capture {capture_id: $capture_id}) "
            "MERGE (x:Extraction {extraction_id: $extraction_id}) "
            "SET x += $props "
            "MERGE (c)-[:HAS_EXTRACTION]->(x)"
        )
        await self._run(
            cypher,
            capture_id=node.capture_id,
            extraction_id=node.extraction_id,
            props=_neo4j_props(node, exclude={"capture_id", "extraction_id"}),
        )
        await self.load_extraction_snapshot(node)
        if _has_price_fields(
            node.price_value,
            node.currency,
            node.raw_price,
            node.raw_currency,
            node.normalized_usd_price,
        ):
            await self.load_extraction_price(PriceNode.from_extraction_node(node))
        await self.load_extraction_promotions(node)
        await self.load_extraction_conditions(node)

    async def write_extraction_result(
        self,
        extraction: ExtractionResult,
        *,
        capture: CaptureResult | RawCapture | None = None,
    ) -> None:
        """Write one ExtractionResult as a downstream graph operation."""

        if self._driver is None:
            logger.info("Neo4j loader has no active driver; skipping extraction ingest")
            return
        await self.ensure_constraints()
        if capture is not None:
            if isinstance(capture, CaptureResult):
                await self.load_capture(CaptureNode.from_capture_result(capture))
            else:
                await self.load_capture(CaptureNode.from_raw_capture(capture))
        await self.load_extraction(ExtractionNode.from_extraction_result(extraction))

    async def write_extraction_results(
        self,
        extractions: Sequence[ExtractionResult],
        *,
        captures_by_id: dict[str, CaptureResult | RawCapture] | None = None,
    ) -> int:
        """Write many ExtractionResult records and return the number accepted."""

        for extraction in extractions:
            await self.write_extraction_result(
                extraction,
                capture=(captures_by_id or {}).get(extraction.capture_id),
            )
        return len(extractions)

    async def batch_ingest(
        self,
        extractions: Sequence[ExtractionResult],
        *,
        captures_by_id: dict[str, CaptureResult | RawCapture] | None = None,
        experiment: ExperimentConfig | None = None,
    ) -> int:
        """Non-blocking Coordinator hook for extraction lineage buffering.

        The Coordinator schedules this method with ``asyncio.create_task``.
        If Neo4j is not configured, the method exits cleanly without affecting
        the capture/review/report fast path.
        """

        if self._driver is None:
            await self.connect()
        if self._driver is None:
            logger.info("Neo4j loader inactive; skipped %d extraction(s)", len(extractions))
            return 0

        await self.ensure_constraints()
        if experiment is not None:
            await self.load_experiment(ExperimentNode.from_experiment_config(experiment))

        for capture in (captures_by_id or {}).values():
            if isinstance(capture, CaptureResult):
                await self.load_capture(CaptureNode.from_capture_result(capture))
            else:
                await self.load_capture(CaptureNode.from_raw_capture(capture))

        for extraction in extractions:
            await self.load_extraction(ExtractionNode.from_extraction_result(extraction))

        logger.info("Neo4j batch ingest accepted %d extraction(s)", len(extractions))
        return len(extractions)

    async def load_observation_price(self, node: PriceNode) -> None:
        cypher = (
            "MERGE (o:Observation {observation_id: $parent_id}) "
            "MERGE (s:Snapshot {snapshot_id: $snapshot_id}) "
            "MERGE (p:Price {price_id: $price_id}) "
            "SET p += $props "
            "MERGE (o)-[:OBSERVED_PRICE]->(p) "
            "MERGE (s)-[:HAS_PRICE]->(p)"
        )
        await self._run(
            cypher,
            parent_id=node.parent_id,
            snapshot_id=_snapshot_id(node.capture_id),
            price_id=node.price_id,
            props=_neo4j_props(node, exclude={"parent_id", "price_id"}),
        )

    async def load_extraction_price(self, node: PriceNode) -> None:
        cypher = (
            "MERGE (x:Extraction {extraction_id: $parent_id}) "
            "MERGE (s:Snapshot {snapshot_id: $snapshot_id}) "
            "MERGE (p:Price {price_id: $price_id}) "
            "SET p += $props "
            "MERGE (x)-[:OBSERVED_PRICE]->(p) "
            "MERGE (s)-[:HAS_PRICE]->(p)"
        )
        await self._run(
            cypher,
            parent_id=node.parent_id,
            snapshot_id=_snapshot_id(node.capture_id),
            price_id=node.price_id,
            props=_neo4j_props(node, exclude={"parent_id", "price_id"}),
        )

    async def load_extraction_snapshot(self, node: ExtractionNode) -> None:
        cypher = (
            "MERGE (c:Capture {capture_id: $capture_id}) "
            "MERGE (x:Extraction {extraction_id: $extraction_id}) "
            "MERGE (s:Snapshot {snapshot_id: $snapshot_id}) "
            "SET s += $props "
            "MERGE (c)-[:HAS_SNAPSHOT]->(s) "
            "MERGE (s)-[:HAS_EXTRACTION]->(x)"
        )
        await self._run(
            cypher,
            capture_id=node.capture_id,
            extraction_id=node.extraction_id,
            snapshot_id=_snapshot_id(node.capture_id),
            props={
                "capture_id": node.capture_id,
                "experiment_id": node.experiment_id,
                "source_hash": node.source_hash,
                "source_hash_kind": node.source_hash_kind,
                "screenshot_path": node.screenshot_path,
                "screenshot_sha256": node.screenshot_sha256,
                "target_block_screenshot_path": node.target_block_screenshot_path,
                "target_block_screenshot_sha256": (
                    node.target_block_screenshot_sha256
                ),
                "extracted_at": node.extracted_at.isoformat(),
            },
        )

    async def load_observation_snapshot_evidence(self, node: ObservationNode) -> None:
        snapshot_id = _snapshot_id(node.capture_id)
        cypher = (
            "MERGE (c:Capture {capture_id: $capture_id}) "
            "MERGE (o:Observation {observation_id: $observation_id}) "
            "MERGE (s:Snapshot {snapshot_id: $snapshot_id}) "
            "SET s += $props "
            "MERGE (c)-[:HAS_SNAPSHOT]->(s) "
            "MERGE (s)-[:HAS_OBSERVATION]->(o)"
        )
        await self._run(
            cypher,
            capture_id=node.capture_id,
            observation_id=node.observation_id,
            snapshot_id=snapshot_id,
            props={
                "capture_id": node.capture_id,
                "experiment_id": node.experiment_id,
                "source_hash": node.source_hash,
                "screenshot_path": node.screenshot_path,
                "screenshot_sha256": node.screenshot_sha256,
                "extracted_at": node.extracted_at.isoformat(),
            },
        )
        await self.load_snapshot_promotions(
            snapshot_id,
            _texts_with_primary(node.promotion_label, node.promotion_texts),
            parent_id=node.observation_id,
            experiment_id=node.experiment_id,
            capture_id=node.capture_id,
        )
        await self.load_snapshot_conditions(
            snapshot_id,
            _texts_with_primary(node.cancellation_policy, node.condition_texts),
            parent_id=node.observation_id,
            experiment_id=node.experiment_id,
            capture_id=node.capture_id,
        )

    async def load_extraction_promotions(self, node: ExtractionNode) -> None:
        await self.load_snapshot_promotions(
            _snapshot_id(node.capture_id),
            _texts_with_primary(node.promotion_label, node.promotion_texts),
            parent_id=node.extraction_id,
            experiment_id=node.experiment_id,
            capture_id=node.capture_id,
        )

    async def load_extraction_conditions(self, node: ExtractionNode) -> None:
        await self.load_snapshot_conditions(
            _snapshot_id(node.capture_id),
            _texts_with_primary(node.cancellation_policy, node.condition_texts),
            parent_id=node.extraction_id,
            experiment_id=node.experiment_id,
            capture_id=node.capture_id,
        )

    async def load_snapshot_promotions(
        self,
        snapshot_id: str,
        texts: Sequence[str],
        *,
        parent_id: str,
        experiment_id: str,
        capture_id: str,
    ) -> None:
        for text in _dedupe_texts(texts):
            text_sha256 = _text_sha256(text)
            cypher = (
                "MERGE (s:Snapshot {snapshot_id: $snapshot_id}) "
                "MERGE (pr:Promotion {text: $text}) "
                "SET pr.text_sha256 = $text_sha256, "
                "pr.promotion_id = $promotion_id "
                "MERGE (s)-[rel:HAS_PROMOTION]->(pr) "
                "SET rel.parent_id = $parent_id, "
                "rel.experiment_id = $experiment_id, "
                "rel.capture_id = $capture_id"
            )
            await self._run(
                cypher,
                snapshot_id=snapshot_id,
                text=text,
                text_sha256=text_sha256,
                promotion_id=f"promotion:{text_sha256}",
                parent_id=parent_id,
                experiment_id=experiment_id,
                capture_id=capture_id,
            )

    async def load_snapshot_conditions(
        self,
        snapshot_id: str,
        texts: Sequence[str],
        *,
        parent_id: str,
        experiment_id: str,
        capture_id: str,
    ) -> None:
        for text in _dedupe_texts(texts):
            text_sha256 = _text_sha256(text)
            cypher = (
                "MERGE (s:Snapshot {snapshot_id: $snapshot_id}) "
                "MERGE (c:Condition {text: $text}) "
                "SET c.text_sha256 = $text_sha256, "
                "c.condition_id = $condition_id "
                "MERGE (s)-[rel:HAS_CONDITION]->(c) "
                "SET rel.parent_id = $parent_id, "
                "rel.experiment_id = $experiment_id, "
                "rel.capture_id = $capture_id"
            )
            await self._run(
                cypher,
                snapshot_id=snapshot_id,
                text=text,
                text_sha256=text_sha256,
                condition_id=f"condition:{text_sha256}",
                parent_id=parent_id,
                experiment_id=experiment_id,
                capture_id=capture_id,
            )

    async def load_report(self, node: ReportNode) -> None:
        cypher = (
            "MERGE (e:Experiment {experiment_id: $experiment_id}) "
            "MERGE (r:Report {report_id: $report_id}) "
            "SET r += $props "
            "MERGE (e)-[:HAS_REPORT]->(r)"
        )
        await self._run(
            cypher,
            experiment_id=node.experiment_id,
            report_id=node.report_id,
            props=_neo4j_props(node, exclude={"experiment_id", "report_id"}),
        )

    async def load_manifest(self, node: ManifestNode) -> None:
        cypher = (
            "MERGE (e:Experiment {experiment_id: $experiment_id}) "
            "MERGE (m:Manifest {manifest_id: $manifest_id}) "
            "SET m += $props "
            "MERGE (e)-[:HAS_MANIFEST]->(m)"
        )
        await self._run(
            cypher,
            experiment_id=node.experiment_id,
            manifest_id=node.manifest_id,
            props=_neo4j_props(node, exclude={"experiment_id", "manifest_id"}),
        )

    async def ingest_run(
        self,
        captures: Sequence[RawCapture | CaptureResult],
        observations: Sequence[OfferObservation | ExtractionResult],
        report: DisparityReport,
        *,
        experiment: ExperimentConfig | None = None,
    ) -> None:
        """Bulk ingest a completed run after the main audit artifacts exist."""

        if self._driver is None:
            logger.info("Neo4j loader has no active driver; skipping run ingest")
            return

        await self.ensure_constraints()
        await self.load_experiment(
            ExperimentNode.from_experiment_config(experiment)
            if experiment
            else ExperimentNode.from_report(report)
        )

        for capture in captures:
            if isinstance(capture, CaptureResult):
                await self.load_capture(CaptureNode.from_capture_result(capture))
            else:
                await self.load_capture(CaptureNode.from_raw_capture(capture))

        for observation in observations:
            if isinstance(observation, ExtractionResult):
                await self.load_extraction(
                    ExtractionNode.from_extraction_result(observation)
                )
            else:
                await self.load_observation(
                    ObservationNode.from_offer_observation(observation)
                )

        await self.load_report(ReportNode.from_report(report))
        if report.evidence_manifest_path and report.evidence_manifest_sha256:
            await self.load_manifest(
                ManifestNode.from_path(
                    report.experiment_id,
                    report.evidence_manifest_path,
                    report.evidence_manifest_sha256,
                )
            )
        logger.info("Neo4j lineage ingest complete for %s", report.experiment_id)

    async def ingest_manifest(self, manifest_path: Path) -> None:
        """Ingest a stored evidence manifest as an offline graph consumer."""

        if self._driver is None:
            logger.info("Neo4j loader has no active driver; skipping manifest ingest")
            return

        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        experiment_id = data["experiment_id"]
        countries = sorted(
            {
                str(capture.get("country", "")).upper()
                for capture in data.get("captures", [])
                if capture.get("country")
            }
        )
        await self.ensure_constraints()
        await self.load_experiment(
            ExperimentNode(
                experiment_id=experiment_id,
                countries=countries,
                n_repetitions=len(data.get("captures", [])),
                study_phase=(data.get("study_design") or {}).get("study_phase"),
                time_window_label=(data.get("study_design") or {}).get(
                    "time_window_label"
                ),
                longitudinal_anchor_experiment_id=(
                    data.get("study_design") or {}
                ).get("longitudinal_anchor_experiment_id"),
                regulatory_context_records=list(
                    data.get("regulatory_context_records") or []
                ),
            )
        )

        manifest_sha = sha256_path(manifest_path)
        await self.load_manifest(
            ManifestNode.from_path(experiment_id, manifest_path, manifest_sha)
        )

        for capture in data.get("captures", []):
            await self.load_capture(
                CaptureNode(
                    capture_id=capture["capture_id"],
                    experiment_id=experiment_id,
                    country=capture.get("country", ""),
                    target_region=capture.get("target_region"),
                    target_postal_code=capture.get("target_postal_code"),
                    audit_group_key=capture.get("audit_group_key"),
                    sample_index=int(capture.get("sample_index", 0)),
                    status=str(capture.get("status", "unknown")),
                    html_path=capture.get("html_path"),
                    html_sha256=capture.get("html_sha256"),
                    screenshot_path=capture.get("screenshot_path"),
                    screenshot_sha256=capture.get("screenshot_sha256"),
                    target_block_screenshot_path=capture.get(
                        "target_block_screenshot_path"
                    ),
                    target_block_screenshot_sha256=capture.get(
                        "target_block_screenshot_sha256"
                    ),
                    dom_composite_hash=(
                        capture.get("dom_subtree_hashes") or {}
                    ).get("composite"),
                    trace_id=capture.get("trace_id"),
                    response_time_ms=capture.get("response_time_ms"),
                    http_status_code=capture.get("http_status_code"),
                    dispatch_jitter_ms=capture.get("dispatch_jitter_ms"),
                    clean_evidence=bool(capture.get("clean_evidence", False)),
                )
            )

        for observation in data.get("observations", []):
            if observation.get("record_type") == "extraction_result":
                await self.load_extraction(
                    ExtractionNode(
                        extraction_id=observation["extraction_id"],
                        capture_id=observation["capture_id"],
                        experiment_id=experiment_id,
                        target_region=observation.get("target_region"),
                        target_postal_code=observation.get("target_postal_code"),
                        audit_group_key=observation.get("audit_group_key"),
                        price_value=observation.get("price_value"),
                        currency=observation.get("currency"),
                        raw_currency=observation.get("raw_currency"),
                        raw_price=observation.get("raw_price"),
                        normalized_usd_price=observation.get("normalized_usd_price"),
                        price_raw_text=observation.get("price_raw_text"),
                        price_basis=observation.get("price_basis"),
                        taxes_included=observation.get("taxes_included"),
                        taxes_fees_texts=list(
                            observation.get("taxes_fees_texts") or []
                        ),
                        included_mandatory_fees_raw=observation.get(
                            "included_mandatory_fees_raw"
                        ),
                        included_mandatory_fees_usd=observation.get(
                            "included_mandatory_fees_usd"
                        ),
                        excluded_mandatory_fees_raw=observation.get(
                            "excluded_mandatory_fees_raw"
                        ),
                        excluded_mandatory_fees_usd=observation.get(
                            "excluded_mandatory_fees_usd"
                        ),
                        gross_price_raw_estimate=observation.get(
                            "gross_price_raw_estimate"
                        ),
                        gross_price_usd_estimate=observation.get(
                            "gross_price_usd_estimate"
                        ),
                        tax_fee_adjustment_note=observation.get(
                            "tax_fee_adjustment_note"
                        ),
                        base_price_raw_estimate=observation.get(
                            "base_price_raw_estimate"
                        ),
                        base_price_usd_estimate=observation.get(
                            "base_price_usd_estimate"
                        ),
                        base_price_adjustment_note=observation.get(
                            "base_price_adjustment_note"
                        ),
                        breakfast_included=observation.get("breakfast_included"),
                        promotion_label=observation.get("promotion_label"),
                        promotion_texts=list(observation.get("promotion_texts") or []),
                        cancellation_policy=observation.get("cancellation_policy"),
                        condition_texts=list(observation.get("condition_texts") or []),
                        room_title=observation.get("room_title"),
                        target_room_title=observation.get("target_room_title"),
                        matched_room_title=observation.get("matched_room_title"),
                        offer_block_sha256=observation.get("offer_block_sha256"),
                        offer_block_match_status=observation.get(
                            "offer_block_match_status"
                        ),
                        offer_block_match_strategy=observation.get(
                            "offer_block_match_strategy"
                        ),
                        source_hash=observation.get("source_hash") or "",
                        source_hash_kind=observation.get("source_hash_kind") or "unknown",
                        html_sha256=observation.get("html_sha256"),
                        screenshot_sha256=observation.get("screenshot_sha256"),
                        screenshot_path=observation.get("screenshot_path"),
                        target_block_screenshot_path=observation.get(
                            "target_block_screenshot_path"
                        ),
                        target_block_screenshot_sha256=observation.get(
                            "target_block_screenshot_sha256"
                        ),
                        extracted_at=_parse_datetime(observation.get("extracted_at")),
                    )
                )
            else:
                await self.load_observation(
                    ObservationNode(
                        observation_id=observation["observation_id"],
                        capture_id=observation["capture_id"],
                        experiment_id=experiment_id,
                        country=observation.get("country"),
                        sample_index=observation.get("sample_index"),
                        price_amount=observation.get("price_value"),
                        currency=observation.get("currency"),
                        raw_currency=observation.get("raw_currency"),
                        raw_price=observation.get("raw_price"),
                        normalized_usd_price=observation.get("normalized_usd_price"),
                        included_mandatory_fees_raw=observation.get(
                            "included_mandatory_fees_raw"
                        ),
                        included_mandatory_fees_usd=observation.get(
                            "included_mandatory_fees_usd"
                        ),
                        excluded_mandatory_fees_raw=observation.get(
                            "excluded_mandatory_fees_raw"
                        ),
                        excluded_mandatory_fees_usd=observation.get(
                            "excluded_mandatory_fees_usd"
                        ),
                        gross_price_raw_estimate=observation.get(
                            "gross_price_raw_estimate"
                        ),
                        gross_price_usd_estimate=observation.get(
                            "gross_price_usd_estimate"
                        ),
                        base_price_raw_estimate=observation.get(
                            "base_price_raw_estimate"
                        ),
                        base_price_usd_estimate=observation.get(
                            "base_price_usd_estimate"
                        ),
                        promotion_label=observation.get("promotion_label"),
                        promotion_texts=list(observation.get("promotion_texts") or []),
                        cancellation_policy=observation.get("cancellation_policy"),
                        condition_texts=list(observation.get("condition_texts") or []),
                        room_title=observation.get("room_title"),
                        source_hash=observation.get("source_hash")
                        or observation.get("dom_composite_hash"),
                        screenshot_path=observation.get("screenshot_path"),
                        screenshot_sha256=observation.get("screenshot_sha256"),
                        llm_used=bool(observation.get("llm_used", False)),
                        llm_model=observation.get("llm_model"),
                        extracted_at=_parse_datetime(observation.get("extracted_at")),
                    )
                )
        logger.info("Neo4j manifest ingest complete for %s", experiment_id)

    async def ingest_extraction_jsonl(self, jsonl_path: Path) -> int:
        """Ingest extraction_recorded events from an append-only JSONL file."""

        if self._driver is None:
            logger.info("Neo4j loader has no active driver; skipping extraction JSONL ingest")
            return 0

        extractions: list[ExtractionResult] = []
        with jsonl_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                event = json.loads(stripped)
                if event.get("event_type") not in {
                    "extraction_recorded",
                    "extraction_result_recorded",
                }:
                    continue
                payload = event.get("extraction") or {
                    key: value
                    for key, value in event.items()
                    if key not in {"event_id", "event_type", "ts", "recorded_at"}
                }
                extractions.append(ExtractionResult.model_validate(payload))

        return await self.write_extraction_results(extractions)

    async def _ensure_unique_constraint(self, spec: _UniqueConstraintSpec) -> None:
        if await self._schema_rule_exists(
            label=spec.label,
            property_name=spec.property_name,
            uniqueness_required=True,
        ):
            return

        cypher = (
            f"CREATE CONSTRAINT {spec.name} IF NOT EXISTS "
            f"FOR (n:{spec.label}) REQUIRE n.{spec.property_name} IS UNIQUE"
        )
        try:
            await self._run(cypher)
        except Exception:
            if await self._schema_rule_exists(
                label=spec.label,
                property_name=spec.property_name,
                uniqueness_required=True,
            ):
                logger.info(
                    "Neo4j constraint already satisfied for :%s(%s)",
                    spec.label,
                    spec.property_name,
                )
                return
            raise

    async def _ensure_index(self, spec: _IndexSpec) -> None:
        if await self._schema_rule_exists(
            label=spec.label,
            property_name=spec.property_name,
            uniqueness_required=False,
        ):
            return

        cypher = (
            f"CREATE INDEX {spec.name} IF NOT EXISTS "
            f"FOR (n:{spec.label}) ON (n.{spec.property_name})"
        )
        try:
            await self._run(cypher)
        except Exception:
            if await self._schema_rule_exists(
                label=spec.label,
                property_name=spec.property_name,
                uniqueness_required=False,
            ):
                logger.info(
                    "Neo4j index already satisfied for :%s(%s)",
                    spec.label,
                    spec.property_name,
                )
                return
            raise

    async def _schema_rule_exists(
        self,
        *,
        label: str,
        property_name: str,
        uniqueness_required: bool,
    ) -> bool:
        constraints = await self._fetch_records(
            "SHOW CONSTRAINTS "
            "YIELD name, type, labelsOrTypes, properties "
            "RETURN name, type, labelsOrTypes, properties"
        )
        for rule in constraints:
            if not _schema_matches(rule, label=label, property_name=property_name):
                continue
            rule_type = str(rule.get("type", "")).upper()
            if "UNIQUE" in rule_type or "UNIQUENESS" in rule_type:
                return True

        indexes = await self._fetch_records(
            "SHOW INDEXES "
            "YIELD name, labelsOrTypes, properties "
            "RETURN name, labelsOrTypes, properties"
        )
        for rule in indexes:
            if _schema_matches(rule, label=label, property_name=property_name):
                if uniqueness_required:
                    logger.info(
                        "Neo4j existing index satisfies legal idempotent state "
                        "for :%s(%s); skipping duplicate constraint creation",
                        label,
                        property_name,
                    )
                return True
        return False

    async def _fetch_records(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        if self._driver is None:
            return []
        async with self._driver.session(database=self._database) as session:
            result = await session.run(cypher, **params)
            records = [dict(record) async for record in result]
            await result.consume()
            return records

    async def _run(self, cypher: str, **params: Any) -> None:
        if self._driver is None:
            return
        async with self._driver.session(database=self._database) as session:
            result = await session.run(cypher, **params)
            await result.consume()


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            normalized = value.replace("Z", "+00:00")
            return datetime.fromisoformat(normalized)
        except ValueError:
            pass
    return datetime.utcnow()


def _schema_matches(
    rule: dict[str, Any],
    *,
    label: str,
    property_name: str,
) -> bool:
    labels = [str(value) for value in _as_list(rule.get("labelsOrTypes"))]
    properties = [str(value) for value in _as_list(rule.get("properties"))]
    return label in labels and properties == [property_name]


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _snapshot_id(capture_id: str) -> str:
    return f"snapshot:{capture_id}"


def _texts_with_primary(primary: str | None, values: Sequence[str]) -> list[str]:
    texts: list[str] = []
    if primary:
        texts.append(primary)
    texts.extend(values)
    return texts


def _has_price_fields(*values: Any) -> bool:
    return any(value is not None for value in values)


def _dedupe_texts(values: Sequence[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = " ".join(str(value).split())
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        deduped.append(cleaned)
        seen.add(key)
    return deduped


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _log_task_failure(task: asyncio.Task[None]) -> None:
    try:
        task.result()
    except asyncio.CancelledError:
        logger.info("Neo4j ingest task was cancelled")
    except Exception as exc:
        logger.error("Neo4j ingest task failed: %s", exc)
