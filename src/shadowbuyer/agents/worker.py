"""Booking Worker node for Route D capture.

The Worker consumes Coordinator-issued request context, fetches HTML through
the Unlocker client, renders a screenshot with a bounded lifecycle anchor, and
immediately hands the paired evidence to the storage boundary.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from shadowbuyer.agents.base import BaseWorker
from shadowbuyer.models.capture import (
    CaptureAttemptMetadata,
    CaptureResult,
    CaptureStatus,
    RawCapture,
)
from shadowbuyer.models.request import CanonicalRequestContext, TargetRequest, WorkerSampleTask
from shadowbuyer.net.headers import build_headers
from shadowbuyer.net.renderer import PlaywrightRenderer, RenderResult
from shadowbuyer.net.unlocker import FetchResult, UnlockerClient
from shadowbuyer.net.url_policy import strip_forced_currency_params
from shadowbuyer.rag.chunker import extract_subtree_hashes
from shadowbuyer.storage.evidence import (
    EvidenceIntegrityError,
    EvidenceManager,
    sha256_bytes,
)

logger = logging.getLogger(__name__)

_PAGE_LOAD_ANCHOR = "domcontentloaded"


class CaptureExecutionError(RuntimeError):
    """Raised after a failed capture has been recorded as dirty evidence."""


class BookingWorker(BaseWorker):
    """High-concurrency stateless capture node for one Booking target request."""

    _header_lock = asyncio.Lock()
    _header_signatures_by_experiment: dict[str, tuple[tuple[str, str], ...]] = {}

    def __init__(
        self,
        agent_id: str | None = None,
        *,
        renderer: PlaywrightRenderer | None = None,
        unlocker: UnlockerClient,
        evidence_manager: EvidenceManager | None = None,
        request_context: CanonicalRequestContext | None = None,
        worker_id: str | None = None,
        screenshot_dir: Path | None = None,
        renderer_timeout_ms: int = 30_000,
        artifacts_root: Path = Path("F:/booking/artifacts"),
        retry_attempts: int = 0,
        retry_backoff_seconds: float = 0.0,
    ) -> None:
        super().__init__(agent_id or worker_id or f"booking-worker-{uuid.uuid4().hex[:8]}")
        self._unlocker = unlocker
        self._renderer = renderer or PlaywrightRenderer(
            output_root=screenshot_dir or artifacts_root / "runs",
            timeout_ms=renderer_timeout_ms,
        )
        self._evidence_manager = evidence_manager or EvidenceManager(artifacts_root)
        self._request_context = request_context
        self._legacy_raw_output = evidence_manager is None and screenshot_dir is not None
        self._retry_attempts = max(0, retry_attempts)
        self._retry_backoff_seconds = max(0.0, retry_backoff_seconds)

    async def get_canonical_headers(
        self,
        request_context: CanonicalRequestContext,
    ) -> dict[str, str]:
        """Return Coordinator-derived headers and reject drift within an experiment."""

        # CEO 学习点：headers 是“设备指纹”的一部分。Worker 只能复用 Coordinator 给的指纹，
        # 这里用签名表防止同一个实验里悄悄出现第二套 headers。
        headers = build_headers(request_context.fingerprint_profile)
        signature = tuple(sorted(headers.items()))

        async with self._header_lock:
            existing = self._header_signatures_by_experiment.get(
                request_context.experiment_id
            )
            if existing is None:
                self._header_signatures_by_experiment[
                    request_context.experiment_id
                ] = signature
            elif existing != signature:
                raise ValueError(
                    "canonical header drift detected for experiment "
                    f"{request_context.experiment_id}"
                )

        return dict(headers)

    async def execute_capture(self, request: TargetRequest) -> CaptureResult:
        """Fetch, render, persist, and return verified capture evidence."""

        raw_capture = await self._collect_raw_capture(request)
        try:
            stored = self._evidence_manager.store_capture(raw_capture)
            if inspect.isawaitable(stored):
                stored = await stored
            return stored
        except EvidenceIntegrityError as exc:
            raise CaptureExecutionError(
                f"capture {raw_capture.capture_id} did not produce clean evidence"
            ) from exc

    async def capture(self, request: TargetRequest) -> CaptureResult:
        """BaseWorker contract: capture one target request."""

        return await self.execute_capture(request)

    async def run(
        self,
        request: TargetRequest | WorkerSampleTask,
    ) -> CaptureResult | RawCapture:
        """Run new TargetRequest flow, with RawCapture compatibility for old tasks."""

        if isinstance(request, WorkerSampleTask):
            target_request = _target_from_task(request)
            if self._legacy_raw_output:
                return await self._collect_raw_capture(target_request)
            return await self._run_capture_preserving_dirty(target_request)
        return await self._run_capture_preserving_dirty(request)

    async def _run_capture_preserving_dirty(
        self,
        request: TargetRequest,
    ) -> CaptureResult | RawCapture:
        """Return dirty RawCapture metadata instead of hiding it behind an exception."""

        raw_capture = await self._collect_raw_capture(request)
        try:
            stored = self._evidence_manager.store_capture(raw_capture)
            if inspect.isawaitable(stored):
                stored = await stored
            return stored
        except EvidenceIntegrityError:
            logger.info(
                "Capture %s persisted as dirty/unverified evidence",
                raw_capture.capture_id,
            )
            return raw_capture

    async def _collect_raw_capture(self, request: TargetRequest) -> RawCapture:
        # Worker 的职责边界：只做 fetch + render + RawCapture 组装。
        # 它不做统计、不写报告，也不决定样本是否能支持结论。
        request_context = self._resolve_request_context(request)
        capture_id = str(uuid.uuid4())
        task_id = request.task_id or capture_id
        country = request.target_country
        target_url = strip_forced_currency_params(request.target_url)
        headers = await self.get_canonical_headers(request_context)
        fetched_at = datetime.now(timezone.utc)
        capture_attempts: list[CaptureAttemptMetadata] = []

        fetch_result = await self._fetch_with_retry(
            target_url=target_url,
            headers=headers,
            country=country,
            postal_code=request.target_postal_code,
            capture_attempts=capture_attempts,
        )
        if fetch_result is None:
            last_attempt = capture_attempts[-1] if capture_attempts else None
            error_detail = (
                f"{last_attempt.error_type}: {last_attempt.error_detail}"
                if last_attempt and last_attempt.error_type
                else "fetch failed before HTML evidence was captured"
            )
            return self._failure_capture(
                capture_id=capture_id,
                task_id=task_id,
                request=request,
                request_context=request_context,
                headers=headers,
                fetched_at=fetched_at,
                status=CaptureStatus.FETCH_ERROR,
                error_detail=error_detail,
                capture_attempts=capture_attempts,
            )

        html_bytes = fetch_result.html
        html_text = html_bytes.decode("utf-8", errors="replace")
        html_sha256 = sha256_bytes(html_bytes)
        status = _status_from_http(fetch_result.status_code)
        dom_hashes = extract_subtree_hashes(html_text)
        rendered = await self._render_with_retry(
            html=html_text,
            target_url=target_url,
            request_context=request_context,
            country=country,
            sample_index=request.sample_index,
            capture_id=capture_id,
            target_room_title=request.target_room_title,
            capture_attempts=capture_attempts,
        )
        if rendered is not None:
            screenshot_path = rendered.screenshot_path
            screenshot_sha256 = rendered.screenshot_sha256
            target_block_screenshot_path = rendered.target_block_screenshot_path
            target_block_screenshot_sha256 = rendered.target_block_screenshot_sha256
            render_completed_at = datetime.now(timezone.utc)
            render_failure = False
            render_error = None
        else:
            # 即使渲染失败，也保留 HTML、attempt metadata 和未验证截图路径；
            # 后续 reviewer/storage 会把它标成 dirty，而不是静默删除。
            last_attempt = capture_attempts[-1] if capture_attempts else None
            screenshot_path = self._unverified_screenshot_path(
                request_context.experiment_id,
                country,
                capture_id,
            )
            screenshot_sha256 = ""
            target_block_screenshot_path = None
            target_block_screenshot_sha256 = None
            render_failure = True
            render_error = (
                f"{last_attempt.error_type}: {last_attempt.error_detail}"
                if last_attempt and last_attempt.error_type
                else "renderer failed before screenshot evidence was captured"
            )
            render_completed_at = None
            status = CaptureStatus.RENDER_ERROR

        return RawCapture(
            capture_id=capture_id,
            task_id=task_id,
            experiment_id=request_context.experiment_id,
            country=country,
            target_region=request.target_region,
            target_postal_code=request.target_postal_code,
            audit_group_key=request.audit_group_key,
            sample_index=request.sample_index,
            target_url=target_url,
            html_bytes=html_bytes,
            html_sha256=html_sha256,
            screenshot_path=screenshot_path,
            screenshot_sha256=screenshot_sha256,
            target_block_screenshot_path=target_block_screenshot_path,
            target_block_screenshot_sha256=target_block_screenshot_sha256,
            render_failure=render_failure,
            dom_subtree_hashes=dom_hashes,
            headers_sent=headers,
            trace_id=request_context.trace_id,
            fingerprint_disclosed=True,
            fetched_at=fetched_at,
            render_completed_at=render_completed_at,
            response_time_ms=fetch_result.response_time_ms,
            status=status,
            http_status_code=fetch_result.status_code,
            error_detail=render_error,
            dispatch_jitter_ms=_dispatch_jitter_ms(request, request_context),
            capture_attempts=capture_attempts,
        )

    async def _fetch_with_retry(
        self,
        *,
        target_url: str,
        headers: dict[str, str],
        country: str,
        postal_code: str | None = None,
        capture_attempts: list[CaptureAttemptMetadata],
    ) -> FetchResult | None:
        total_attempts = self._retry_attempts + 1
        for attempt_index in range(1, total_attempts + 1):
            started_at = datetime.now(timezone.utc)
            try:
                fetch_kwargs = {
                    "url": target_url,
                    "canonical_headers": headers,
                    "country": country,
                }
                if postal_code:
                    fetch_kwargs["postal_code"] = postal_code
                result = await self._unlocker.fetch(**fetch_kwargs)
            except Exception as exc:
                backoff = _retry_backoff_seconds(
                    attempt_index,
                    total_attempts,
                    self._retry_backoff_seconds,
                )
                capture_attempts.append(
                    CaptureAttemptMetadata(
                        attempt_index=attempt_index,
                        phase="fetch",
                        status="error",
                        started_at=started_at,
                        completed_at=datetime.now(timezone.utc),
                        error_type=type(exc).__name__,
                        error_detail=str(exc),
                        backoff_seconds=backoff,
                    )
                )
                logger.warning(
                    "Unlocker fetch attempt %d/%d failed for %s [%s]: %s",
                    attempt_index,
                    total_attempts,
                    target_url,
                    country,
                    exc,
                )
                if backoff > 0:
                    await asyncio.sleep(backoff)
                continue

            retryable = _retryable_http_status(result.status_code)
            should_retry = retryable and attempt_index < total_attempts
            backoff = (
                _retry_backoff_seconds(
                    attempt_index,
                    total_attempts,
                    self._retry_backoff_seconds,
                )
                if should_retry
                else 0.0
            )
            capture_attempts.append(
                CaptureAttemptMetadata(
                    attempt_index=attempt_index,
                    phase="fetch",
                    status="retryable_http_status" if retryable else "success",
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc),
                    response_time_ms=result.response_time_ms,
                    http_status_code=result.status_code,
                    backoff_seconds=backoff,
                )
            )
            if should_retry:
                logger.warning(
                    "Unlocker fetch attempt %d/%d returned retryable HTTP %s "
                    "for %s [%s]",
                    attempt_index,
                    total_attempts,
                    result.status_code,
                    target_url,
                    country,
                )
                if backoff > 0:
                    await asyncio.sleep(backoff)
                continue
            return result
        return None

    async def _render_with_retry(
        self,
        *,
        html: str,
        target_url: str,
        request_context: CanonicalRequestContext,
        country: str,
        sample_index: int,
        capture_id: str,
        target_room_title: str | None,
        capture_attempts: list[CaptureAttemptMetadata],
    ) -> RenderResult | None:
        total_attempts = self._retry_attempts + 1
        for attempt_index in range(1, total_attempts + 1):
            started_at = datetime.now(timezone.utc)
            render_capture_id = (
                capture_id
                if attempt_index == 1
                else f"{capture_id}.render_retry{attempt_index}"
            )
            try:
                rendered = await self._renderer.render_html(
                    html=html,
                    target_url=target_url,
                    request_context=request_context,
                    country=country,
                    sample_index=sample_index,
                    capture_id=render_capture_id,
                    wait_until=_PAGE_LOAD_ANCHOR,
                    target_room_title=target_room_title,
                )
            except Exception as exc:
                backoff = _retry_backoff_seconds(
                    attempt_index,
                    total_attempts,
                    self._retry_backoff_seconds,
                )
                capture_attempts.append(
                    CaptureAttemptMetadata(
                        attempt_index=attempt_index,
                        phase="render",
                        status="error",
                        started_at=started_at,
                        completed_at=datetime.now(timezone.utc),
                        error_type=type(exc).__name__,
                        error_detail=str(exc),
                        backoff_seconds=backoff,
                    )
                )
                logger.warning(
                    "Renderer attempt %d/%d failed for capture %s: %s",
                    attempt_index,
                    total_attempts,
                    capture_id,
                    exc,
                )
                if backoff > 0:
                    await asyncio.sleep(backoff)
                continue

            capture_attempts.append(
                CaptureAttemptMetadata(
                    attempt_index=attempt_index,
                    phase="render",
                    status="success",
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc),
                    backoff_seconds=0.0,
                )
            )
            return rendered
        return None

    def _resolve_request_context(
        self,
        request: TargetRequest,
    ) -> CanonicalRequestContext:
        request_context = request.request_context or self._request_context
        if request_context is None:
            raise ValueError(
                "TargetRequest must include a Coordinator-issued request_context "
                "or BookingWorker must be initialized with one"
            )
        if request.experiment_id and request.experiment_id != request_context.experiment_id:
            raise ValueError("TargetRequest experiment_id does not match request_context")
        return request_context

    def _failure_capture(
        self,
        *,
        capture_id: str,
        task_id: str,
        request: TargetRequest,
        request_context: CanonicalRequestContext,
        headers: dict[str, str],
        fetched_at: datetime,
        status: CaptureStatus,
        error_detail: str,
        http_status_code: int | None = None,
        capture_attempts: list[CaptureAttemptMetadata] | None = None,
    ) -> RawCapture:
        html_bytes = b""
        return RawCapture(
            capture_id=capture_id,
            task_id=task_id,
            experiment_id=request_context.experiment_id,
            country=request.target_country,
            target_region=request.target_region,
            target_postal_code=request.target_postal_code,
            audit_group_key=request.audit_group_key,
            sample_index=request.sample_index,
            target_url=strip_forced_currency_params(request.target_url),
            html_bytes=html_bytes,
            html_sha256=sha256_bytes(html_bytes),
            screenshot_path=self._unverified_screenshot_path(
                request_context.experiment_id,
                request.target_country,
                capture_id,
            ),
            screenshot_sha256="",
            render_failure=True,
            headers_sent=headers,
            trace_id=request_context.trace_id,
            fingerprint_disclosed=True,
            fetched_at=fetched_at,
            response_time_ms=0,
            status=status,
            http_status_code=http_status_code,
            error_detail=error_detail,
            dispatch_jitter_ms=_dispatch_jitter_ms(request, request_context),
            capture_attempts=list(capture_attempts or []),
        )

    def _unverified_screenshot_path(
        self,
        experiment_id: str,
        country: str,
        capture_id: str,
    ) -> Path:
        root = self._evidence_manager.artifacts_root
        return root / "runs" / experiment_id / country.upper() / f"{capture_id}.unverified.png"


def _target_from_task(task: WorkerSampleTask) -> TargetRequest:
    return TargetRequest(
        target_url=task.target_url,
        task_id=task.task_id,
        experiment_id=task.experiment_id,
        sample_index=task.sample_index,
        target_country=task.country,
        target_region=task.target_region,
        target_postal_code=task.target_postal_code,
        audit_group_key=task.audit_group_key,
        jitter_offset_ms=task.request_context.jitter_disclosed_ms,
        request_context=task.request_context,
    )


def _status_from_http(http_status: int | None) -> CaptureStatus:
    if http_status is None:
        return CaptureStatus.FETCH_ERROR
    if http_status == 403:
        return CaptureStatus.BLOCKED
    if http_status >= 400:
        return CaptureStatus.FETCH_ERROR
    return CaptureStatus.SUCCESS


def _retryable_http_status(http_status: int | None) -> bool:
    if http_status is None:
        return True
    return http_status == 429 or http_status >= 500


def _retry_backoff_seconds(
    attempt_index: int,
    total_attempts: int,
    base_seconds: float,
) -> float:
    if attempt_index >= total_attempts or base_seconds <= 0:
        return 0.0
    return base_seconds * (2 ** max(0, attempt_index - 1))


def _dispatch_jitter_ms(
    request: TargetRequest,
    request_context: CanonicalRequestContext,
) -> int:
    return request_context.jitter_disclosed_ms or request.jitter_offset_ms


# Compatibility name used by the current coordinator skeleton.
Worker = BookingWorker
