"""D-Day SG vs US MVP smoke test for AEAF Booking audits."""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import logging
import os
import uuid
from contextlib import AsyncExitStack
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from dotenv import load_dotenv

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.coordinator import Coordinator
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.worker import BookingWorker
from shadowbuyer.config import Settings, get_settings
from shadowbuyer.graph.loader import Neo4jLoader
from shadowbuyer.models.capture import CaptureResult, RawCapture
from shadowbuyer.models.experiment import ExperimentConfig, JitterPolicy
from shadowbuyer.models.extraction import ExtractionResult, OfferObservation
from shadowbuyer.models.report import DisparityLabel, DisparityReport
from shadowbuyer.models.request import TargetRequest, WorkerSampleTask
from shadowbuyer.net.headers import DEFAULT_FINGERPRINT
from shadowbuyer.net.renderer import PlaywrightRenderer
from shadowbuyer.net.unlocker import UnlockerClient
from shadowbuyer.net.url_policy import strip_forced_currency_params
from shadowbuyer.storage.evidence import EvidenceManager


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = PROJECT_ROOT / "evidence" / "d_day_smoke"
AUDIT_LOG_PATH = EVIDENCE_ROOT / "audit-log" / "audit.jsonl"
GRAPH_WAIT_SECONDS = 60.0

logger = logging.getLogger(__name__)
_trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "trace_id",
    default="unbound",
)


class TraceLoggingBookingWorker(BookingWorker):
    """BookingWorker wrapper that binds request trace_id into log records."""

    async def run(  # type: ignore[override]
        self,
        request: TargetRequest | WorkerSampleTask,
    ) -> CaptureResult | RawCapture:
        token = _trace_id_var.set(_request_trace_id(request))
        try:
            return await super().run(request)
        finally:
            _trace_id_var.reset(token)


class DDayNeo4jLoader(Neo4jLoader):
    """Neo4j loader that records downstream failures on the report object."""

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        *,
        evidence_manager: EvidenceManager,
        database: str = "neo4j",
        enabled: bool = True,
    ) -> None:
        super().__init__(
            uri,
            user,
            password,
            database=database,
            enabled=enabled,
        )
        self.graph_failures: list[str] = []
        self._evidence_manager = evidence_manager

    async def ingest_run(
        self,
        captures: Sequence[RawCapture | CaptureResult],
        observations: Sequence[OfferObservation | ExtractionResult],
        report: DisparityReport,
        *,
        experiment: ExperimentConfig | None = None,
    ) -> None:
        try:
            await super().ingest_run(
                captures,
                observations,
                report,
                experiment=experiment,
            )
        except Exception as exc:
            note = (
                "Neo4j lineage ingest failed during D-Day smoke test: "
                f"{type(exc).__name__}: {exc}"
            )
            _append_unique(report.methodology_notes, note)
            self.graph_failures.append(note)
            _append_audit_event_best_effort(
                self._evidence_manager,
                "d_day_neo4j_ingest_failed",
                {
                    "experiment_id": report.experiment_id,
                    "report_id": report.report_id,
                    "error_type": type(exc).__name__,
                    "error_detail": str(exc),
                },
            )
            raise


async def main_async() -> dict[str, Any]:
    """Run the D-Day SG/US smoke test and return a terminal summary."""

    run_trace_id = f"d-day-{uuid.uuid4()}"
    token = _trace_id_var.set(run_trace_id)
    try:
        load_dotenv(PROJECT_ROOT / ".env")
        _configure_logging()
        settings = get_settings()
        evidence_manager = EvidenceManager(
            EVIDENCE_ROOT,
            audit_log_path=AUDIT_LOG_PATH,
        )
        config = _experiment_config()
        _log_start(config)

        graph_notes: list[str] = []
        neo4j_loader = DDayNeo4jLoader(
            settings.neo4j_uri,
            settings.neo4j_user,
            settings.neo4j_password,
            database=settings.neo4j_database,
            enabled=True,
            evidence_manager=evidence_manager,
        )
        await _connect_neo4j(neo4j_loader, graph_notes, evidence_manager)

        routing_notes: list[str] = []
        async with AsyncExitStack() as stack:
            unlockers = [
                await stack.enter_async_context(
                    _build_unlocker(settings, slot=index, routing_notes=routing_notes)
                )
                for index in range(1, 4)
            ]
            renderer = PlaywrightRenderer(
                output_root=EVIDENCE_ROOT / "runs",
                timeout_ms=settings.renderer_timeout_ms,
                full_page=True,
                headless=True,
            )
            workers = [
                TraceLoggingBookingWorker(
                    agent_id=f"d-day-booking-worker-{index}",
                    renderer=renderer,
                    unlocker=unlocker,
                    evidence_manager=evidence_manager,
                    artifacts_root=EVIDENCE_ROOT,
                    retry_attempts=settings.retry_attempts,
                    retry_backoff_seconds=settings.retry_backoff_seconds,
                )
                for index, unlocker in enumerate(unlockers, start=1)
            ]
            coordinator = Coordinator(
                workers=workers,
                extraction_reviewer=ExtractionReviewer(
                    reviewer_id="d-day-extraction-reviewer",
                    llm_model=settings.llm_model,
                    llm_api_key=settings.openai_api_key or settings.anthropic_api_key,
                    llm_base_url=settings.llm_base_url,
                    llm_max_tokens=settings.llm_max_tokens,
                    use_screenshot=True,
                ),
                audit_reviewer=AuditReviewer(
                    reviewer_id="d-day-audit-reviewer",
                    significance_alpha=0.05,
                    min_samples_per_country=5,
                ),
                neo4j_loader=neo4j_loader,
                evidence_manager=evidence_manager,
            )

            report = await coordinator.run_experiment(config)
            _append_notes(report, graph_notes)
            _append_notes(report, routing_notes)
            await _settle_graph_ingest(
                coordinator,
                report,
                evidence_manager,
                timeout_seconds=GRAPH_WAIT_SECONDS,
            )

        final_report_path = _persist_final_report_if_needed(
            report,
            evidence_manager,
            graph_notes + routing_notes + neo4j_loader.graph_failures,
        )
        await neo4j_loader.close()

        artifact_summary = _verify_evidence_chain(
            report.evidence_manifest_path,
            report.evidence_manifest_sha256,
        )
        summary = _terminal_summary(report, artifact_summary, final_report_path)
        logger.info("D-Day smoke complete: %s", json.dumps(summary, sort_keys=True))
        return summary
    finally:
        _trace_id_var.reset(token)


def _configure_logging() -> None:
    old_factory = logging.getLogRecordFactory()

    def record_factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = old_factory(*args, **kwargs)
        record.trace_id = _trace_id_var.get()
        return record

    logging.setLogRecordFactory(record_factory)
    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s [%(levelname)s] trace_id=%(trace_id)s "
            "%(name)s: %(message)s"
        ),
    )


def _experiment_config() -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id=_experiment_id(),
        target_url_template=_booking_standard_search_url(),
        countries=["SG", "US"],
        repetitions_per_country=25,
        sampling_window_seconds=600,
        fingerprint_profile=DEFAULT_FINGERPRINT,
        jitter_policy=JitterPolicy(enabled=True, max_ms=1500),
        max_workers=3,
        notes=(
            "D-Day MVP smoke: SG vs US spatially variant pricing audit. "
            "Screenshot is the visual evidence anchor; HTML is support evidence."
        ),
    )


def _experiment_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"d-day-sg-us-{stamp}"


def _booking_standard_search_url() -> str:
    checkin = date.today() + timedelta(days=45)
    checkout = checkin + timedelta(days=1)
    return strip_forced_currency_params(
        "https://www.booking.com/searchresults.html"
        "?ss=Paris"
        "&dest_type=city"
        "&lang=en-gb"
        "&group_adults=2"
        "&no_rooms=1"
        "&group_children=0"
        f"&checkin={checkin.isoformat()}"
        f"&checkout={checkout.isoformat()}"
    )


async def _connect_neo4j(
    loader: DDayNeo4jLoader,
    graph_notes: list[str],
    evidence_manager: EvidenceManager,
) -> None:
    try:
        await loader.connect()
        if getattr(loader, "_driver", None) is None:
            note = (
                "Neo4j lineage loader did not establish an active driver before "
                "D-Day capture; graph ingest will be recorded as unavailable."
            )
            graph_notes.append(note)
            _append_audit_event_best_effort(
                evidence_manager,
                "d_day_neo4j_connect_unavailable",
                {"note": note},
            )
            return
        await loader.ensure_constraints()
    except Exception as exc:
        note = (
            "Neo4j connectivity or constraint verification failed before "
            f"D-Day capture: {type(exc).__name__}: {exc}"
        )
        graph_notes.append(note)
        _append_audit_event_best_effort(
            evidence_manager,
            "d_day_neo4j_connect_failed",
            {
                "error_type": type(exc).__name__,
                "error_detail": str(exc),
            },
        )


def _build_unlocker(
    settings: Settings,
    *,
    slot: int,
    routing_notes: list[str],
) -> UnlockerClient:
    username = _env_any(
        f"BRIGHTDATA_USERNAME_{slot}",
        f"BRD_UNLOCKER_USER_{slot}",
        default="",
    )
    password = _env_any(
        f"BRIGHTDATA_PASSWORD_{slot}",
        f"BRD_UNLOCKER_PASS_{slot}",
        default="",
    )
    host = _env_any(
        f"BRIGHTDATA_HOST_{slot}",
        f"BRD_HOST_{slot}",
        default=settings.brightdata_host,
    )
    port = int(
        _env_any(
            f"BRIGHTDATA_PORT_{slot}",
            f"BRD_PORT_{slot}",
            default=str(settings.brightdata_port),
        )
    )

    if username and password:
        logger.info("Worker slot %d uses indexed Bright Data proxy credentials", slot)
        return UnlockerClient(
            brightdata_username=username,
            brightdata_password=password,
            brightdata_host=host,
            brightdata_port=port,
        )

    if _username_has_country_template(settings.brightdata_username):
        logger.info("Worker slot %d uses templated Bright Data proxy credentials", slot)
        return UnlockerClient(
            brightdata_username=settings.brightdata_username,
            brightdata_password=settings.brightdata_password,
            brightdata_host=host,
            brightdata_port=port,
        )

    if settings.brightdata_api_key:
        note = (
            "D-Day runner used Bright Data API country payload routing because "
            "indexed or templated per-country proxy usernames were not configured."
        )
        _append_unique(routing_notes, note)
        logger.info("Worker slot %d uses Bright Data API country routing", slot)
        return UnlockerClient(
            api_key=settings.brightdata_api_key,
            endpoint=settings.brightdata_unlocker_endpoint,
            brightdata_username="",
            brightdata_password="",
        )

    note = (
        "D-Day runner used base proxy credentials without a visible country "
        "routing template; regional routing must be verified in evidence notes."
    )
    _append_unique(routing_notes, note)
    logger.warning("Worker slot %d uses base proxy credentials", slot)
    return UnlockerClient(
        brightdata_username=settings.brightdata_username,
        brightdata_password=settings.brightdata_password,
        brightdata_host=host,
        brightdata_port=port,
    )


async def _settle_graph_ingest(
    coordinator: Coordinator,
    report: DisparityReport,
    evidence_manager: EvidenceManager,
    *,
    timeout_seconds: float,
) -> None:
    tasks = list(getattr(coordinator, "_background_tasks", set()) or [])
    if not tasks:
        return

    done, pending = await asyncio.wait(tasks, timeout=timeout_seconds)
    for task in done:
        try:
            task.result()
        except asyncio.CancelledError:
            note = "Neo4j lineage ingest task was cancelled during D-Day shutdown."
            _append_unique(report.methodology_notes, note)
        except Exception as exc:
            note = (
                "Neo4j lineage ingest exception captured by D-Day runner: "
                f"{type(exc).__name__}: {exc}"
            )
            _append_unique(report.methodology_notes, note)

    if pending:
        note = (
            f"Neo4j lineage ingest did not finish within {timeout_seconds:.1f}s; "
            "capture, manifest, and report artifacts were already persisted."
        )
        _append_unique(report.methodology_notes, note)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        _append_audit_event_best_effort(
            evidence_manager,
            "d_day_neo4j_ingest_timeout",
            {"experiment_id": report.experiment_id, "timeout_seconds": timeout_seconds},
        )


def _persist_final_report_if_needed(
    report: DisparityReport,
    evidence_manager: EvidenceManager,
    possible_notes: Sequence[str],
) -> Path | None:
    if not possible_notes:
        return None
    final_path = evidence_manager.persist_report(report)
    _append_audit_event_best_effort(
        evidence_manager,
        "d_day_final_report_recorded",
        {
            "experiment_id": report.experiment_id,
            "report_id": report.report_id,
            "report_path": str(final_path),
            "report_sha256": report.report_sha256,
        },
    )
    return final_path


def _verify_evidence_chain(
    manifest_path: Path | None,
    expected_manifest_sha256: str | None,
) -> dict[str, Any]:
    if manifest_path is None or not Path(manifest_path).exists():
        return {
            "manifest_present": False,
            "html_files_verified": 0,
            "png_files_verified": 0,
            "clean_captures": 0,
            "failed_or_unverified_captures": 0,
            "manifest_sha256_ok": False,
            "mismatches": ["manifest_missing"],
        }

    manifest = Path(manifest_path)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    captures = data.get("captures", [])
    mismatches: list[str] = []
    html_ok = 0
    png_ok = 0
    clean = 0

    actual_manifest_sha256 = _sha256_path(manifest)
    if expected_manifest_sha256 and actual_manifest_sha256 != expected_manifest_sha256:
        mismatches.append("manifest_sha256_mismatch")

    for capture in captures:
        capture_id = str(capture.get("capture_id", "<unknown>"))
        if _path_sha_matches(capture.get("html_path"), capture.get("html_sha256")):
            html_ok += 1
        else:
            mismatches.append(f"{capture_id}:html")
        if _path_sha_matches(
            capture.get("screenshot_path"),
            capture.get("screenshot_sha256"),
        ):
            png_ok += 1
        else:
            mismatches.append(f"{capture_id}:png")
        if capture.get("clean_evidence"):
            clean += 1

    return {
        "manifest_present": True,
        "manifest_path": str(manifest),
        "manifest_sha256_ok": actual_manifest_sha256 == expected_manifest_sha256,
        "total_captures": len(captures),
        "html_files_verified": html_ok,
        "png_files_verified": png_ok,
        "clean_captures": clean,
        "failed_or_unverified_captures": len(captures) - clean,
        "mismatches": mismatches,
    }


def _terminal_summary(
    report: DisparityReport,
    artifact_summary: dict[str, Any],
    final_report_path: Path | None,
) -> dict[str, Any]:
    total = int(artifact_summary.get("total_captures", report.n_total_samples) or 0)
    clean = int(artifact_summary.get("clean_captures", 0) or 0)
    failed = int(artifact_summary.get("failed_or_unverified_captures", 0) or 0)
    return {
        "experiment_id": report.experiment_id,
        "report_id": report.report_id,
        "p_value": report.primary_p_value,
        "is_significant": report.is_significant,
        "price_disparity_label": DisparityLabel.PRICE_DISPARITY in report.labels,
        "labels": [label.value for label in report.labels],
        "capture_success": clean,
        "capture_failed_or_unverified": failed,
        "capture_success_rate": clean / total if total else 0.0,
        "price_observations": sum(aggregate.n_success for aggregate in report.aggregates),
        "price_null_or_failed": sum(aggregate.n_failed for aggregate in report.aggregates),
        "manifest_path": (
            str(report.evidence_manifest_path) if report.evidence_manifest_path else None
        ),
        "manifest_sha256": report.evidence_manifest_sha256,
        "report_sha256": report.report_sha256,
        "final_report_path": str(final_report_path) if final_report_path else None,
        "evidence_root": str(EVIDENCE_ROOT),
        "artifact_summary": artifact_summary,
    }


def _log_start(config: ExperimentConfig) -> None:
    logger.info(
        "Starting D-Day smoke experiment=%s countries=%s repetitions=%d "
        "sampling_window=%ds jitter_max_ms=%d",
        config.experiment_id,
        ",".join(config.countries),
        config.repetitions_per_country,
        config.sampling_window_seconds,
        config.jitter_policy.max_ms,
    )


def _request_trace_id(request: TargetRequest | WorkerSampleTask) -> str:
    if isinstance(request, WorkerSampleTask):
        return request.request_context.trace_id
    if request.request_context is not None:
        return request.request_context.trace_id
    return "missing-request-trace"


def _env_any(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name)
        if value:
            return value.strip().strip("\"'")
    return default


def _username_has_country_template(username: str) -> bool:
    lowered = username.lower()
    return (
        "{country}" in username
        or "{COUNTRY}" in username
        or "{country_lower}" in lowered
        or "{country_upper}" in lowered
    )


def _append_notes(report: DisparityReport, notes: Sequence[str]) -> None:
    for note in notes:
        _append_unique(report.methodology_notes, note)


def _append_unique(notes: list[str], note: str) -> None:
    if note and note not in notes:
        notes.append(note)


def _append_audit_event_best_effort(
    evidence_manager: EvidenceManager,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    try:
        evidence_manager.append_audit_event(event_type, payload)
    except Exception as exc:
        logger.warning("Failed to append audit event %s: %s", event_type, exc)


def _path_sha_matches(path_value: Any, expected_sha256: Any) -> bool:
    if not path_value or not expected_sha256:
        return False
    path = Path(str(path_value))
    if not path.exists() or not path.is_file():
        return False
    return _sha256_path(path) == str(expected_sha256).lower()


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    summary = asyncio.run(main_async())
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
