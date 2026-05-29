"""Regression tests for the latest architecture review findings."""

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
from shadowbuyer.graph.loader import Neo4jLoader
from shadowbuyer.models.capture import CaptureStatus, RawCapture
from shadowbuyer.models.experiment import ExperimentConfig, FingerprintProfile
from shadowbuyer.models.extraction import ExtractionResult
from shadowbuyer.models.report import DisparityLabel, DisparityReport
from shadowbuyer.models.request import CanonicalRequestContext, TargetRequest
from shadowbuyer.storage.evidence import EvidenceManager, sha256_bytes


def test_hackathon_country_probe_allows_four_workers() -> None:
    config = _config(countries=["US", "SG", "GB", "DE"])
    config.max_workers = 4

    coordinator = Coordinator(
        workers=[_TimedWorker(slow_country="none") for _ in range(4)],  # type: ignore[list-item]
        extraction_reviewer=_NoopReviewer(),  # type: ignore[arg-type]
        audit_reviewer=_NoopAuditReviewer(),  # type: ignore[arg-type]
        neo4j_loader=_NoopLoader(),  # type: ignore[arg-type]
        evidence_manager=EvidenceManager(Path("unused")),
    )

    coordinator._validate_topology(config)


def test_hackathon_country_probe_rejects_more_than_four_workers() -> None:
    with pytest.raises(ValueError):
        ExperimentConfig(
            experiment_id="exp-too-many-workers",
            target_url_template="https://example.com/{country}",
            countries=["US"],
            repetitions_per_country=1,
            sampling_window_seconds=1,
            fingerprint_profile=FingerprintProfile(
                user_agent="ReviewTest/1.0",
                accept_language="en-US",
            ),
            max_workers=5,
        )


def _config(
    *,
    experiment_id: str = "exp-review",
    countries: list[str] | None = None,
) -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id=experiment_id,
        target_url_template="https://example.com/{country}",
        countries=countries or ["CN", "US"],
        repetitions_per_country=1,
        sampling_window_seconds=1,
        fingerprint_profile=FingerprintProfile(
            user_agent="ReviewTest/1.0",
            accept_language="en-US",
        ),
        max_workers=2,
    )


def _request(
    config: ExperimentConfig,
    country: str,
    sample_index: int = 0,
) -> TargetRequest:
    context = CanonicalRequestContext(
        trace_id=f"trace-{country}-{sample_index}",
        experiment_id=config.experiment_id,
        issued_at=datetime.now(timezone.utc),
        fingerprint_profile=config.fingerprint_profile,
    )
    return TargetRequest(
        target_url=f"https://example.com/{country.lower()}",
        task_id=f"task-{country}-{sample_index}",
        experiment_id=config.experiment_id,
        sample_index=sample_index,
        target_country=country,
        request_context=context,
    )


def _raw_capture(
    request: TargetRequest,
    *,
    html: bytes = b"<html><body>USD 123</body></html>",
    screenshot_path: Path | None = None,
    screenshot_sha256: str | None = None,
    status: CaptureStatus = CaptureStatus.SUCCESS,
) -> RawCapture:
    return RawCapture(
        capture_id=f"cap-{request.task_id}",
        task_id=request.task_id or "task",
        experiment_id=request.experiment_id,
        country=request.target_country,
        sample_index=request.sample_index,
        target_url=request.target_url,
        html_bytes=html,
        html_sha256=sha256_bytes(html),
        screenshot_path=screenshot_path or Path("missing.png"),
        screenshot_sha256=screenshot_sha256 or ("0" * 64),
        headers_sent={"User-Agent": "ReviewTest/1.0"},
        trace_id=request.request_context.trace_id if request.request_context else "trace",
        fetched_at=datetime.now(timezone.utc),
        response_time_ms=10,
        status=status,
        http_status_code=200 if status == CaptureStatus.SUCCESS else None,
    )


class _TimedWorker:
    def __init__(self, slow_country: str) -> None:
        self._slow_country = slow_country

    async def run(self, request: TargetRequest) -> RawCapture:
        if request.target_country == self._slow_country:
            await asyncio.sleep(5)
        else:
            await asyncio.sleep(0.01)
        return _raw_capture(request)


class _NoopReviewer:
    async def run(self, *_: Any, **__: Any) -> list[ExtractionResult]:
        return []


class _NoopAuditReviewer:
    async def run(self, *_: Any, **__: Any) -> DisparityReport:
        raise AssertionError("not used in this test")


class _NoopLoader:
    async def ingest_run(self, *_: Any, **__: Any) -> None:
        return None


def test_dispatch_timeout_preserves_completed_capture(tmp_path: Path) -> None:
    asyncio.run(_dispatch_timeout_preserves_completed_capture(tmp_path))


async def _dispatch_timeout_preserves_completed_capture(tmp_path: Path) -> None:
    config = _config()
    config.sampling_window_seconds = 0.05
    coordinator = Coordinator(
        workers=[_TimedWorker(slow_country="US")],
        extraction_reviewer=_NoopReviewer(),
        audit_reviewer=_NoopAuditReviewer(),
        neo4j_loader=_NoopLoader(),
        evidence_manager=EvidenceManager(tmp_path, audit_log_path=tmp_path / "audit.jsonl"),
    )
    requests = [_request(config, "CN"), _request(config, "US")]

    results = await coordinator._dispatch_requests(requests, config)

    assert len(results) == 2
    assert results[0].status == CaptureStatus.SUCCESS
    assert results[0].capture_id == "cap-task-CN-0"
    assert results[1].status == CaptureStatus.TIMEOUT


def test_extraction_gate_blocks_success_capture_without_screenshot(
    tmp_path: Path,
) -> None:
    asyncio.run(_extraction_gate_blocks_success_capture_without_screenshot(tmp_path))


async def _extraction_gate_blocks_success_capture_without_screenshot(
    tmp_path: Path,
) -> None:
    config = _config(countries=["CN"])
    capture = _raw_capture(
        _request(config, "CN"),
        screenshot_path=tmp_path / "missing.png",
        screenshot_sha256=hashlib.sha256(b"missing").hexdigest(),
    )
    reviewer = ExtractionReviewer("extract-review")

    result = await reviewer.extract(capture)

    assert result.price_value is None
    assert "clean_evidence_gate_failed" in (result.extraction_note or "")
    assert "screenshot_artifact_missing_or_mismatched" in (
        result.extraction_note or ""
    )


def test_audit_reviewer_routes_underpowered_samples_to_insufficient_data() -> None:
    asyncio.run(_audit_reviewer_routes_underpowered_samples_to_insufficient_data())


async def _audit_reviewer_routes_underpowered_samples_to_insufficient_data() -> None:
    observations = [
        _extraction(country="CN", sample_index=index, price=100.0 + index)
        for index in range(3)
    ] + [
        _extraction(country="US", sample_index=index, price=120.0 + index)
        for index in range(3)
    ]
    reviewer = AuditReviewer("audit-review", min_samples_per_country=5)

    report = await reviewer.run(observations, "exp-underpowered", ["CN", "US"])

    assert report.stat_tests == []
    assert report.pairwise_differences == []
    assert DisparityLabel.INSUFFICIENT_DATA in report.labels
    assert DisparityLabel.NO_DISPARITY not in report.labels


class _RecordingLoader:
    def __init__(self) -> None:
        self.called = asyncio.Event()
        self.report_sha256: str | None = None
        self.manifest_sha256: str | None = None
        self.n_captures = 0
        self.n_observations = 0

    async def ingest_run(
        self,
        captures: list[RawCapture],
        observations: list[ExtractionResult],
        report: DisparityReport,
        *,
        experiment: ExperimentConfig | None = None,
    ) -> None:
        self.report_sha256 = report.report_sha256
        self.manifest_sha256 = report.evidence_manifest_sha256
        self.n_captures = len(captures)
        self.n_observations = len(observations)
        self.called.set()


class _PersistableWorker:
    def __init__(self, screenshot_dir: Path) -> None:
        self._screenshot_dir = screenshot_dir

    async def run(self, request: TargetRequest) -> RawCapture:
        screenshot_bytes = f"screenshot:{request.task_id}".encode("utf-8")
        screenshot_path = self._screenshot_dir / f"{request.task_id}.png"
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        screenshot_path.write_bytes(screenshot_bytes)
        return _raw_capture(
            request,
            screenshot_path=screenshot_path,
            screenshot_sha256=sha256_bytes(screenshot_bytes),
        )


def test_graph_ingest_is_scheduled_after_report_and_manifest_persist(
    tmp_path: Path,
) -> None:
    asyncio.run(_graph_ingest_is_scheduled_after_report_and_manifest_persist(tmp_path))


async def _graph_ingest_is_scheduled_after_report_and_manifest_persist(
    tmp_path: Path,
) -> None:
    config = _config(experiment_id="exp-graph", countries=["CN"])
    loader = _RecordingLoader()
    coordinator = Coordinator(
        workers=[_PersistableWorker(tmp_path / "screenshots")],
        extraction_reviewer=ExtractionReviewer("extract-review"),
        audit_reviewer=AuditReviewer("audit-review"),
        neo4j_loader=loader,
        evidence_manager=EvidenceManager(tmp_path, audit_log_path=tmp_path / "audit.jsonl"),
    )

    report = await coordinator.run_experiment(config)
    await asyncio.wait_for(loader.called.wait(), timeout=1)

    assert report.report_sha256 is not None
    assert loader.report_sha256 == report.report_sha256
    assert loader.manifest_sha256 == report.evidence_manifest_sha256
    assert loader.n_captures == 1
    assert loader.n_observations == 1


class _FailingResult:
    async def consume(self) -> None:
        return None


class _FailingSession:
    async def __aenter__(self) -> "_FailingSession":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def run(self, *_: Any, **__: Any) -> _FailingResult:
        raise RuntimeError("neo4j write exploded")


class _FailingDriver:
    def session(self, *_: Any, **__: Any) -> _FailingSession:
        return _FailingSession()


def test_neo4j_run_re_raises_write_failure() -> None:
    asyncio.run(_neo4j_run_re_raises_write_failure())


async def _neo4j_run_re_raises_write_failure() -> None:
    loader = Neo4jLoader("bolt://example", "neo4j", "pw")
    loader._driver = _FailingDriver()

    with pytest.raises(RuntimeError, match="neo4j write exploded"):
        await loader._run("RETURN 1")


def _extraction(country: str, sample_index: int, price: float) -> ExtractionResult:
    return ExtractionResult(
        extraction_id=f"x-{country}-{sample_index}",
        capture_id=f"c-{country}-{sample_index}",
        experiment_id="exp-underpowered",
        proxy_country=country,
        sample_index=sample_index,
        price_value=price,
        currency="USD",
        source_hash="a" * 64,
        source_hash_kind="html_sha256",
    )
