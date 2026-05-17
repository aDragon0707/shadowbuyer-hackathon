"""Coordinator node for the 1-3-1 Booking audit pipeline."""

from __future__ import annotations

import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.base import BaseCoordinator
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.worker import BookingWorker
from shadowbuyer.graph.loader import Neo4jLoader
from shadowbuyer.models.capture import CaptureResult, CaptureStatus, RawCapture
from shadowbuyer.models.experiment import ExperimentConfig
from shadowbuyer.models.extraction import ExtractionResult
from shadowbuyer.models.metadata import DueDiligenceChecklistItem
from shadowbuyer.models.report import DisparityReport
from shadowbuyer.models.request import CanonicalRequestContext, TargetRequest
from shadowbuyer.net.url_policy import strip_forced_currency_params
from shadowbuyer.stats.fx import current_fx_rate_records
from shadowbuyer.storage.evidence import (
    EvidenceIntegrityError,
    EvidenceManager,
    sha256_bytes,
)

logger = logging.getLogger(__name__)

AuditReport = DisparityReport
CaptureEvidence = CaptureResult | RawCapture


class Coordinator(BaseCoordinator):
    """Central scheduler for Coordinator -> Workers -> Reviewers -> report."""

    def __init__(
        self,
        agent_id: str | None = None,
        *,
        workers: Sequence[BookingWorker],
        extraction_reviewer: ExtractionReviewer,
        audit_reviewer: AuditReviewer,
        neo4j_loader: Neo4jLoader,
        evidence_manager: EvidenceManager,
        coordinator_id: str | None = None,
    ) -> None:
        super().__init__(agent_id or coordinator_id or "coordinator")
        if not workers:
            raise ValueError("Coordinator requires at least one BookingWorker")
        if len(workers) > 3:
            raise ValueError("1-3-1 topology allows at most 3 active workers")
        self._workers = list(workers)
        self._extraction_reviewer = extraction_reviewer
        self._audit_reviewer = audit_reviewer
        self._neo4j_loader = neo4j_loader
        self._evidence_manager = evidence_manager
        self._background_tasks: set[asyncio.Task[object]] = set()

    async def coordinate(self, config: ExperimentConfig) -> AuditReport:
        """BaseCoordinator contract: execute one bounded experiment."""

        return await self.run_experiment(config)

    async def run_experiment(self, config: ExperimentConfig) -> AuditReport:
        """Run capture, extraction, async graph buffering, audit, and reporting."""

        self._validate_topology(config)
        trace_id = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc)
        logger.info(
            "Experiment %s started with %d target(s) x %d repetition(s)",
            config.experiment_id,
            len(config.geo_targets),
            config.repetitions_per_country,
        )
        self._evidence_manager.append_audit_event(
            "experiment_start",
            {
                "experiment_id": config.experiment_id,
                "trace_id": trace_id,
                "countries": config.countries,
                "geo_targets": [
                    target.model_dump(mode="json") for target in config.geo_targets
                ],
                "repetitions_per_country": config.repetitions_per_country,
                "sampling_window_seconds": config.sampling_window_seconds,
                "fingerprint_controlled": True,
                "jitter_enabled": config.jitter_policy.enabled,
                "jitter_max_ms": config.jitter_policy.max_ms,
                "target_room_title": config.target_room_title,
            },
        )

        requests = self._build_requests(config, trace_id)
        captures = await self._dispatch_requests(requests, config)
        captures = [self._store_if_raw(capture) for capture in captures]

        extractions = await self._extraction_reviewer.run(captures)
        for extraction in extractions:
            self._evidence_manager.persist_extraction_result(extraction)

        report = await self._audit_reviewer.run(
            extractions,
            config.experiment_id,
            _analysis_group_keys(config),
        )
        report.jitter_disclosed = config.jitter_policy.enabled
        report.fingerprint_controlled = True
        report.repeated_sampling_used = config.repetitions_per_country > 1
        report.n_countries = len(config.countries)
        report.n_total_samples = len(captures)
        report.geo_preflight_records = list(config.geo_preflight_records)
        report.study_design = config.study_design
        report.regulatory_context_records = list(config.regulatory_context_records)
        report.due_diligence_checklist = _build_due_diligence_checklist(
            config,
            captures,
            extractions,
        )
        if not report.fx_rate_records:
            report.fx_rate_records = current_fx_rate_records()
        if report.statistical_summary is not None:
            report.statistical_summary.fx_rate_records = list(report.fx_rate_records)
            report.statistical_summary.study_design = report.study_design
            report.statistical_summary.regulatory_context_records = list(
                report.regulatory_context_records
            )
            report.statistical_summary.due_diligence_checklist = list(
                report.due_diligence_checklist
            )
        report.methodology_notes.extend(
            [
                (
                    "Coordinator applied dispatch-only millisecond jitter; "
                    "canonical fingerprint headers were not changed by jitter."
                ),
                (
                    f"Sampling window configured as "
                    f"{config.sampling_window_seconds}s; started_at={started_at.isoformat()}."
                ),
            ]
        )
        if config.target_room_title:
            report.methodology_notes.append(
                "Same-offer extraction gate enabled: target_room_title="
                f"{config.target_room_title!r}. Samples without a matched target "
                "offer block or target-block price remain recorded with null price."
            )
        report.methodology_notes.append(
            "Study design metadata: "
            f"phase={config.study_design.study_phase}, "
            f"time_window={config.study_design.time_window_label}, "
            "anchor_experiment_id="
            f"{config.study_design.longitudinal_anchor_experiment_id}."
        )
        report.methodology_notes.append(
            "Regulatory-context metadata is used only for transparency-asymmetry "
            "and regulatory-arbitrage research grouping; it is not a legal "
            "classification of any captured sample."
        )

        manifest_path, manifest_sha256 = self._evidence_manager.write_manifest(
            captures,
            extractions,
            config.experiment_id,
            geo_preflight_records=report.geo_preflight_records,
            fx_rate_records=report.fx_rate_records,
            study_design=report.study_design,
            regulatory_context_records=report.regulatory_context_records,
            due_diligence_checklist=report.due_diligence_checklist,
        )
        report.evidence_manifest_path = manifest_path
        report.evidence_manifest_sha256 = manifest_sha256
        report_path = self._evidence_manager.persist_report(report)
        self._schedule_graph_ingest(config, captures, extractions, report)

        self._evidence_manager.append_audit_event(
            "experiment_complete",
            {
                "experiment_id": config.experiment_id,
                "report_id": report.report_id,
                "report_path": str(report_path),
                "report_sha256": report.report_sha256,
                "manifest_path": str(manifest_path),
                "manifest_sha256": manifest_sha256,
                "labels": [label.value for label in report.labels],
                "primary_p_value": report.primary_p_value,
                "is_significant": report.is_significant,
            },
        )
        logger.info(
            "Experiment %s complete: report=%s labels=%s p=%s",
            config.experiment_id,
            report.report_id,
            [label.value for label in report.labels],
            report.primary_p_value,
        )
        return report

    async def run(self, config: ExperimentConfig) -> AuditReport:  # type: ignore[override]
        """Compatibility entry used by earlier skeleton code."""

        return await self.run_experiment(config)

    def _build_requests(
        self,
        config: ExperimentConfig,
        trace_id: str,
    ) -> list[TargetRequest]:
        # CEO 学习点：这里把“实验计划”展开成一个个最小任务。
        # 外层按 sample_index 轮转，再遍历国家/地区，避免先跑完一个国家再跑另一个国家。
        base_context = CanonicalRequestContext(
            trace_id=trace_id,
            experiment_id=config.experiment_id,
            issued_at=datetime.now(timezone.utc),
            fingerprint_profile=config.fingerprint_profile,
        )
        requests: list[TargetRequest] = []
        for sample_index in range(config.repetitions_per_country):
            for geo_target in config.geo_targets:
                jitter_ms = _jitter_ms(config)
                request_context = base_context.model_copy(
                    update={"jitter_disclosed_ms": jitter_ms}
                )
                requests.append(
                    TargetRequest(
                        target_url=_target_url(
                            config.target_url_template,
                            geo_target.country,
                        ),
                        task_id=str(uuid.uuid4()),
                        experiment_id=config.experiment_id,
                        sample_index=sample_index,
                        target_country=geo_target.country,
                        target_region=geo_target.region_label,
                        target_postal_code=geo_target.postal_code,
                        audit_group_key=geo_target.audit_group_key,
                        target_room_title=config.target_room_title,
                        jitter_offset_ms=jitter_ms,
                        request_context=request_context,
                    )
                )
        return requests

    async def _dispatch_requests(
        self,
        requests: list[TargetRequest],
        config: ExperimentConfig,
    ) -> list[CaptureEvidence]:
        # CEO 学习点：Semaphore 就像操作系统里的并发闸门。
        # 它限制同一时刻最多只有 max_workers 个 Worker 在跑，保护 1-3-1 拓扑。
        semaphore = asyncio.Semaphore(min(len(self._workers), config.max_workers))

        async def run_one(index: int, request: TargetRequest) -> CaptureEvidence:
            worker = self._workers[index % len(self._workers)]
            async with semaphore:
                if request.jitter_offset_ms:
                    await asyncio.sleep(request.jitter_offset_ms / 1000)
                try:
                    result = await worker.run(request)
                    if isinstance(result, (CaptureResult, RawCapture)):
                        return result
                    raise TypeError(f"unexpected worker result type: {type(result)!r}")
                except Exception as exc:
                    logger.exception("Worker failed for task %s", request.task_id)
                    return self._failed_capture_from_exception(request, exc)

        tasks = [
            asyncio.create_task(
                run_one(index, request),
                name=f"capture-{config.experiment_id}-{request.task_id}",
            )
            for index, request in enumerate(requests)
        ]
        task_to_index = {task: index for index, task in enumerate(tasks)}
        done, pending = await asyncio.wait(
            tasks,
            timeout=config.sampling_window_seconds,
        )

        # 证据规则：超时不是“丢掉样本”，而是转成 TIMEOUT dirty sample 写进 manifest。
        results: list[CaptureEvidence | None] = [None] * len(requests)
        for task in done:
            index = task_to_index[task]
            request = requests[index]
            try:
                results[index] = task.result()
            except asyncio.CancelledError:
                results[index] = self._failed_capture_from_timeout(request)
            except Exception as exc:
                logger.exception("Worker task failed after dispatch")
                results[index] = self._failed_capture_from_exception(request, exc)

        if pending:
            logger.error(
                "Sampling window exceeded for experiment %s; preserving %d "
                "completed capture(s), cancelling %d pending capture(s)",
                config.experiment_id,
                len(done),
                len(pending),
            )
            for task in pending:
                index = task_to_index[task]
                results[index] = self._failed_capture_from_timeout(requests[index])
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

        finalized: list[CaptureEvidence] = []
        for index, result in enumerate(results):
            if result is None:
                result = self._failed_capture_from_timeout(requests[index])
            finalized.append(result)
        return finalized

    def _store_if_raw(self, capture: CaptureEvidence) -> CaptureEvidence:
        if isinstance(capture, CaptureResult):
            return capture

        try:
            stored = self._evidence_manager.store_capture(capture)
        except EvidenceIntegrityError:
            logger.info(
                "Raw capture %s persisted as dirty/unverified evidence",
                capture.capture_id,
            )
            return capture
        return stored

    def _schedule_graph_ingest(
        self,
        config: ExperimentConfig,
        captures: Sequence[CaptureEvidence],
        extractions: Sequence[ExtractionResult],
        report: DisparityReport,
    ) -> None:
        # Neo4j 只做下游 lineage 消费者；这里创建后台任务，不阻塞 capture/review 主链路。
        task = asyncio.create_task(
            self._neo4j_loader.ingest_run(
                captures,
                extractions,
                report,
                experiment=config,
            ),
            name=f"neo4j-ingest-run-{config.experiment_id}",
        )
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        task.add_done_callback(self._record_graph_task_result)
        self._evidence_manager.append_audit_event(
            "neo4j_ingest_scheduled",
            {
                "experiment_id": config.experiment_id,
                "report_id": report.report_id,
                "report_sha256": report.report_sha256,
                "manifest_path": str(report.evidence_manifest_path),
                "manifest_sha256": report.evidence_manifest_sha256,
                "n_extractions": len(extractions),
                "lineage_scope": "captures_extractions_report_manifest",
                "non_blocking": True,
            },
        )

    def _record_graph_task_result(self, task: asyncio.Task[object]) -> None:
        task_name = task.get_name()
        try:
            result = task.result()
        except asyncio.CancelledError:
            logger.info("Background Neo4j ingest task was cancelled")
            self._append_graph_audit_event(
                "neo4j_ingest_cancelled",
                {"task_name": task_name},
            )
        except Exception as exc:
            logger.error("Background Neo4j ingest task failed: %s", exc)
            self._append_graph_audit_event(
                "neo4j_ingest_failed",
                {
                    "task_name": task_name,
                    "error_type": type(exc).__name__,
                    "error_detail": str(exc),
                },
            )
        else:
            logger.info("Background Neo4j ingest task completed: %s", result)
            self._append_graph_audit_event(
                "neo4j_ingest_completed",
                {"task_name": task_name, "result": result},
            )

    def _append_graph_audit_event(
        self,
        event_type: str,
        payload: dict[str, object],
    ) -> None:
        try:
            self._evidence_manager.append_audit_event(event_type, payload)
        except Exception as exc:
            logger.warning("Failed to append graph audit event %s: %s", event_type, exc)

    def _validate_topology(self, config: ExperimentConfig) -> None:
        if config.max_workers > 3:
            raise ValueError("ExperimentConfig.max_workers must preserve 1-3-1 <= 3")
        if len(self._workers) > config.max_workers:
            logger.info(
                "Coordinator has %d workers; limiting active concurrency to %d",
                len(self._workers),
                config.max_workers,
            )

    def _failed_capture_from_exception(
        self,
        request: TargetRequest,
        exc: Exception,
    ) -> RawCapture:
        status = (
            CaptureStatus.TIMEOUT
            if isinstance(exc, asyncio.TimeoutError)
            else CaptureStatus.FETCH_ERROR
        )
        return self._failed_capture(
            request,
            status=status,
            error_detail=f"{type(exc).__name__}: {exc}",
        )

    def _failed_capture_from_timeout(self, request: TargetRequest) -> RawCapture:
        return self._failed_capture(
            request,
            status=CaptureStatus.TIMEOUT,
            error_detail=(
                "sampling window exceeded before this sample returned a clean "
                "capture result"
            ),
        )

    def _failed_capture(
        self,
        request: TargetRequest,
        *,
        status: CaptureStatus,
        error_detail: str,
    ) -> RawCapture:
        context = request.request_context
        if context is None:
            raise ValueError("failed TargetRequest is missing request_context")
        html_bytes = b""
        capture_id = str(uuid.uuid4())
        html_sha = sha256_bytes(html_bytes)
        return RawCapture(
            capture_id=capture_id,
            task_id=request.task_id or capture_id,
            experiment_id=context.experiment_id,
            country=request.target_country,
            target_region=request.target_region,
            target_postal_code=request.target_postal_code,
            audit_group_key=request.audit_group_key,
            sample_index=request.sample_index,
            target_url=request.target_url,
            html_bytes=html_bytes,
            html_sha256=html_sha,
            screenshot_path=_unverified_screenshot_path(
                self._evidence_manager.artifacts_root,
                context.experiment_id,
                request.target_country,
                capture_id,
            ),
            screenshot_sha256="",
            render_failure=True,
            headers_sent={},
            trace_id=context.trace_id,
            fingerprint_disclosed=True,
            fetched_at=datetime.now(timezone.utc),
            response_time_ms=0,
            status=status,
            error_detail=error_detail,
            dispatch_jitter_ms=request.jitter_offset_ms,
            capture_attempts=[],
        )


def _jitter_ms(config: ExperimentConfig) -> int:
    if not config.jitter_policy.enabled or config.jitter_policy.max_ms <= 0:
        return 0
    return random.randint(0, config.jitter_policy.max_ms)


def _target_url(template: str, country: str) -> str:
    if "{country" in template or "{COUNTRY" in template:
        return strip_forced_currency_params(
            template.format(country=country.lower(), COUNTRY=country.upper())
        )
    return strip_forced_currency_params(template)


def _analysis_group_keys(config: ExperimentConfig) -> list[str]:
    """Return stable stats groups, splitting one country by ZIP when needed."""

    groups: list[str] = []
    for target in config.geo_targets:
        group = target.audit_group_key or target.country
        if group not in groups:
            groups.append(group)
    return groups or list(config.countries)


def _build_due_diligence_checklist(
    config: ExperimentConfig,
    captures: Sequence[CaptureEvidence],
    extractions: Sequence[ExtractionResult],
) -> list[DueDiligenceChecklistItem]:
    """Build a report-level defensibility checklist from run artifacts."""

    clean_successes = [
        capture
        for capture in captures
        if _capture_status_value(capture) == CaptureStatus.SUCCESS.value
        and getattr(capture, "html_sha256", None)
        and getattr(capture, "screenshot_sha256", None)
    ]
    target_crop_count = sum(
        1
        for capture in clean_successes
        if getattr(capture, "target_block_screenshot_sha256", None)
    )
    matched_targets = sum(
        1
        for extraction in extractions
        if extraction.offer_block_match_status == "matched"
    )
    base_null_count = sum(
        1
        for extraction in extractions
        if extraction.base_price_usd_estimate is None
    )
    base_present_count = sum(
        1
        for extraction in extractions
        if extraction.base_price_usd_estimate is not None
    )

    return [
        DueDiligenceChecklistItem(
            item_id="geo_preflight",
            area="geo_control",
            status=(
                "satisfied"
                if config.geo_preflight_records
                and all(record.passed for record in config.geo_preflight_records)
                else "needs_review"
            ),
            note=(
                f"{len(config.geo_preflight_records)} geo preflight record(s) "
                "persisted before Booking capture."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="visual_evidence",
            area="evidence_integrity",
            status="satisfied" if len(clean_successes) == len(captures) else "needs_review",
            note=(
                f"{len(clean_successes)}/{len(captures)} capture(s) have success "
                "status with HTML and screenshot hashes."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="target_block_visual_qa",
            area="visual_qa",
            status=(
                "not_applicable"
                if not config.target_room_title
                else "satisfied"
                if target_crop_count == len(clean_successes)
                else "needs_review"
            ),
            note=(
                f"{target_crop_count}/{len(clean_successes)} clean capture(s) "
                "carry target-block crop hashes."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="same_offer_gate",
            area="extraction_validity",
            status=(
                "not_applicable"
                if not config.target_room_title
                else "satisfied"
                if matched_targets == len(extractions)
                else "needs_review"
            ),
            note=f"{matched_targets}/{len(extractions)} extraction(s) matched target offer block.",
        ),
        DueDiligenceChecklistItem(
            item_id="price_integrity_hash",
            area="evidence_integrity",
            status="satisfied" if extractions else "needs_review",
            note=(
                "Evidence manifests compute a per-extraction "
                "price_integrity_hash that binds exact extracted price fields "
                "to HTML, screenshot, target-block, offer-block, and source "
                "hashes. Null price values are included as null, not inferred."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="repeated_sampling",
            area="statistical_design",
            status="satisfied" if config.repetitions_per_country >= 10 else "needs_review",
            note=(
                f"repetitions_per_country={config.repetitions_per_country}; "
                "professor target is 10+ for bounded-window runs."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="longitudinal_design",
            area="academic_moat",
            status=(
                "satisfied"
                if config.study_design.study_phase
                in {"time_stability", "dynamic_requery", "checkin_proximity"}
                or config.study_design.longitudinal_anchor_experiment_id
                else "planned"
            ),
            note=(
                f"study_phase={config.study_design.study_phase}; "
                f"time_window={config.study_design.time_window_label}; "
                "anchor="
                f"{config.study_design.longitudinal_anchor_experiment_id}."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="regulatory_context",
            area="regulatory_arbitrage_model",
            status=(
                "satisfied" if config.regulatory_context_records else "needs_review"
            ),
            note=(
                f"{len(config.regulatory_context_records)} regulatory-context "
                "record(s) attached as non-legal research metadata."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="base_rate_boundary",
            area="claim_boundary",
            status="satisfied",
            note=(
                f"base_price_usd_estimate present for {base_present_count} "
                f"extraction(s), null for {base_null_count}; null is preserved "
                "when visible evidence cannot support stripping."
            ),
        ),
        DueDiligenceChecklistItem(
            item_id="claim_boundary",
            area="external_communications",
            status="satisfied",
            note=(
                "Report labels describe consumer-facing transparency/price "
                "signals only; no legal discrimination, illegality, or "
                "investment advice claim is made."
            ),
        ),
    ]


def _capture_status_value(capture: CaptureEvidence) -> str | None:
    status = getattr(capture, "status", None)
    if isinstance(status, CaptureStatus):
        return status.value
    if status is None:
        return None
    return str(status)


def _unverified_screenshot_path(
    artifacts_root: Path,
    experiment_id: str,
    country: str,
    capture_id: str,
) -> Path:
    return (
        artifacts_root
        / "runs"
        / experiment_id
        / country.upper()
        / f"{capture_id}.unverified.png"
    )
