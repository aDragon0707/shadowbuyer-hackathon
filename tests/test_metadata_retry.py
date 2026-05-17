"""Run metadata and retry preservation tests."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.coordinator import Coordinator
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.worker import BookingWorker
from shadowbuyer.models.capture import CaptureStatus, RawCapture
from shadowbuyer.models.experiment import ExperimentConfig, FingerprintProfile
from shadowbuyer.models.metadata import FXRateRecord, GeoPreflightRecord, StudyDesignMetadata
from shadowbuyer.models.request import CanonicalRequestContext, TargetRequest
from shadowbuyer.net.renderer import RenderResult
from shadowbuyer.net.unlocker import FetchResult
from shadowbuyer.stats.fx import FX_RATE_SOURCE, SGD_TO_USD_RATE, current_fx_rate_records
from shadowbuyer.storage.evidence import EvidenceManager, sha256_bytes, write_manifest


class _RetryFetchUnlocker:
    def __init__(self) -> None:
        self.calls = 0

    async def fetch(
        self,
        url: str,
        canonical_headers: dict[str, str],
        country: str,
    ) -> FetchResult:
        self.calls += 1
        if self.calls == 1:
            raise TimeoutError("socket timed out")
        return FetchResult(
            status_code=200,
            html=b"<html><body>Price US$123</body></html>",
            headers_received={},
            response_time_ms=42,
        )


class _StaticUnlocker:
    async def fetch(
        self,
        url: str,
        canonical_headers: dict[str, str],
        country: str,
    ) -> FetchResult:
        return FetchResult(
            status_code=200,
            html=b"<html><body>Price US$123</body></html>",
            headers_received={},
            response_time_ms=21,
        )


class _WritingRenderer:
    def __init__(self, output_dir: Path, *, fail_first: bool = False) -> None:
        self.output_dir = output_dir
        self.fail_first = fail_first
        self.calls = 0

    async def render_html(self, **kwargs: Any) -> RenderResult:
        self.calls += 1
        if self.fail_first and self.calls == 1:
            raise RuntimeError("chromium timed out")
        capture_id = kwargs["capture_id"]
        path = self.output_dir / f"{capture_id}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        content = f"png:{capture_id}".encode("utf-8")
        path.write_bytes(content)
        return RenderResult(
            screenshot_path=path,
            screenshot_sha256=sha256_bytes(content),
        )


class _DirtyRenderer:
    async def render_html(self, **_: Any) -> RenderResult:
        raise RuntimeError("renderer never produced a screenshot")


class _NoopLoader:
    async def ingest_run(self, *_: Any, **__: Any) -> None:
        return None


class _PersistableWorker:
    def __init__(self, screenshot_dir: Path) -> None:
        self.screenshot_dir = screenshot_dir

    async def run(self, request: TargetRequest) -> RawCapture:
        screenshot_bytes = b"report-metadata-screenshot"
        screenshot_path = self.screenshot_dir / f"{request.task_id}.png"
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        screenshot_path.write_bytes(screenshot_bytes)
        html = b"<html><body>US$123</body></html>"
        return RawCapture(
            capture_id=f"cap-{request.task_id}",
            task_id=request.task_id or "task",
            experiment_id=request.experiment_id or "exp",
            country=request.target_country,
            sample_index=request.sample_index,
            target_url=request.target_url,
            html_bytes=html,
            html_sha256=sha256_bytes(html),
            screenshot_path=screenshot_path,
            screenshot_sha256=sha256_bytes(screenshot_bytes),
            headers_sent={"User-Agent": "MetaTest/1.0"},
            trace_id=request.request_context.trace_id if request.request_context else "trace",
            fetched_at=datetime.now(timezone.utc),
            response_time_ms=10,
            status=CaptureStatus.SUCCESS,
            http_status_code=200,
        )


def _request(experiment_id: str = "exp-retry") -> TargetRequest:
    profile = FingerprintProfile(user_agent="MetaTest/1.0", accept_language="en-US")
    context = CanonicalRequestContext(
        trace_id="trace-retry",
        experiment_id=experiment_id,
        issued_at=datetime.now(timezone.utc),
        fingerprint_profile=profile,
    )
    return TargetRequest(
        target_url="https://example.com/hotel",
        task_id="task-retry",
        experiment_id=experiment_id,
        sample_index=0,
        target_country="US",
        request_context=context,
    )


def test_manifest_records_geo_preflight_and_fx_metadata(tmp_path: Path) -> None:
    geo = GeoPreflightRecord(
        expected_country="SG",
        observed_country="SG",
        preflight_url="https://lumtest.com/myip.json",
        passed=True,
        response_sha256=hashlib.sha256(b"geo").hexdigest(),
    )
    fx = current_fx_rate_records()

    manifest_path, _ = write_manifest(
        [],
        [],
        "exp-meta",
        tmp_path,
        geo_preflight_records=[geo],
        fx_rate_records=fx,
    )

    data = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
    assert data["summary"]["geo_preflight_record_count"] == 1
    assert data["geo_preflight_records"][0]["passed"] is True
    sgd = next(row for row in data["fx_rate_records"] if row["currency_code"] == "SGD")
    assert sgd["rate_to_usd"] == pytest.approx(SGD_TO_USD_RATE)
    assert sgd["source"] == FX_RATE_SOURCE


def test_worker_retries_fetch_and_preserves_attempt_metadata(tmp_path: Path) -> None:
    asyncio.run(_worker_retries_fetch_and_preserves_attempt_metadata(tmp_path))


async def _worker_retries_fetch_and_preserves_attempt_metadata(tmp_path: Path) -> None:
    worker = BookingWorker(
        agent_id="retry-worker",
        unlocker=_RetryFetchUnlocker(),  # type: ignore[arg-type]
        renderer=_WritingRenderer(tmp_path / "screenshots"),  # type: ignore[arg-type]
        evidence_manager=EvidenceManager(tmp_path),
        retry_attempts=1,
        retry_backoff_seconds=0,
    )

    capture = await worker.run(_request())

    assert capture.status == CaptureStatus.SUCCESS
    attempts = capture.capture_attempts
    assert [(attempt.phase, attempt.status) for attempt in attempts] == [
        ("fetch", "error"),
        ("fetch", "success"),
        ("render", "success"),
    ]
    assert attempts[0].error_type == "TimeoutError"


def test_worker_retries_render_and_manifest_records_attempts(tmp_path: Path) -> None:
    asyncio.run(_worker_retries_render_and_manifest_records_attempts(tmp_path))


async def _worker_retries_render_and_manifest_records_attempts(tmp_path: Path) -> None:
    worker = BookingWorker(
        agent_id="render-retry-worker",
        unlocker=_StaticUnlocker(),  # type: ignore[arg-type]
        renderer=_WritingRenderer(tmp_path / "screenshots", fail_first=True),  # type: ignore[arg-type]
        evidence_manager=EvidenceManager(tmp_path),
        retry_attempts=1,
        retry_backoff_seconds=0,
    )

    capture = await worker.run(_request("exp-render-retry"))
    manifest_path, _ = write_manifest(
        [capture],
        [],
        "exp-render-retry",
        tmp_path,
        fx_rate_records=current_fx_rate_records(),
    )

    attempts = capture.capture_attempts
    assert [(attempt.phase, attempt.status) for attempt in attempts] == [
        ("fetch", "success"),
        ("render", "error"),
        ("render", "success"),
    ]

    data = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
    manifest_attempts = data["captures"][0]["capture_attempts"]
    assert manifest_attempts[1]["error_type"] == "RuntimeError"
    assert manifest_attempts[2]["status"] == "success"


def test_dirty_render_failure_keeps_failed_attempts_in_manifest(tmp_path: Path) -> None:
    asyncio.run(_dirty_render_failure_keeps_failed_attempts_in_manifest(tmp_path))


async def _dirty_render_failure_keeps_failed_attempts_in_manifest(tmp_path: Path) -> None:
    worker = BookingWorker(
        agent_id="dirty-render-worker",
        unlocker=_StaticUnlocker(),  # type: ignore[arg-type]
        renderer=_DirtyRenderer(),  # type: ignore[arg-type]
        evidence_manager=EvidenceManager(tmp_path),
        retry_attempts=1,
        retry_backoff_seconds=0,
    )

    capture = await worker.run(_request("exp-dirty-render"))
    manifest_path, _ = write_manifest([capture], [], "exp-dirty-render", tmp_path)

    assert isinstance(capture, RawCapture)
    assert capture.status == CaptureStatus.RENDER_ERROR
    assert [attempt.status for attempt in capture.capture_attempts] == [
        "success",
        "error",
        "error",
    ]

    data = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
    assert data["captures"][0]["status"] == "render_error"
    assert data["captures"][0]["clean_evidence"] is False
    assert len(data["captures"][0]["capture_attempts"]) == 3


def test_coordinator_report_carries_geo_preflight_and_fx(tmp_path: Path) -> None:
    asyncio.run(_coordinator_report_carries_geo_preflight_and_fx(tmp_path))


async def _coordinator_report_carries_geo_preflight_and_fx(tmp_path: Path) -> None:
    config = ExperimentConfig(
        experiment_id="exp-report-meta",
        target_url_template="https://example.com/{country}",
        countries=["US", "GB"],
        repetitions_per_country=1,
        sampling_window_seconds=5,
        fingerprint_profile=FingerprintProfile(
            user_agent="MetaTest/1.0",
            accept_language="en-US",
        ),
        max_workers=1,
        geo_preflight_records=[
            GeoPreflightRecord(
                expected_country="US",
                observed_country="US",
                passed=True,
                preflight_url="https://lumtest.com/myip.json",
            ),
            GeoPreflightRecord(
                expected_country="GB",
                observed_country="GB",
                passed=True,
                preflight_url="https://lumtest.com/myip.json",
            )
        ],
        study_design=StudyDesignMetadata(
            study_phase="time_stability",
            time_window_label="24h_repeat",
            longitudinal_anchor_experiment_id="exp-baseline",
        ),
    )
    coordinator = Coordinator(
        workers=[_PersistableWorker(tmp_path / "screenshots")],  # type: ignore[list-item]
        extraction_reviewer=ExtractionReviewer("extract-meta"),
        audit_reviewer=AuditReviewer("audit-meta"),
        neo4j_loader=_NoopLoader(),  # type: ignore[arg-type]
        evidence_manager=EvidenceManager(tmp_path, audit_log_path=tmp_path / "audit.jsonl"),
    )

    report = await coordinator.run_experiment(config)

    assert report.geo_preflight_records[0].passed is True
    assert report.study_design.study_phase == "time_stability"
    assert report.study_design.longitudinal_anchor_experiment_id == "exp-baseline"
    assert {record.country_code for record in report.regulatory_context_records} == {
        "US",
        "GB",
    }
    assert report.due_diligence_checklist
    assert any(item.item_id == "regulatory_context" for item in report.due_diligence_checklist)
    sgd = next(row for row in report.fx_rate_records if row.currency_code == "SGD")
    assert sgd.rate_to_usd == pytest.approx(SGD_TO_USD_RATE)
    assert report.evidence_manifest_path is not None
    data = __import__("json").loads(
        Path(report.evidence_manifest_path).read_text(encoding="utf-8")
    )
    assert data["summary"]["geo_preflight_record_count"] == 2
    assert data["summary"]["regulatory_context_record_count"] == 2
    assert data["study_design"]["study_phase"] == "time_stability"
    assert data["summary"]["fx_rate_record_count"] >= 2
