"""Smoke test for BookingWorker capture -> render -> evidence storage."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timezone

from shadowbuyer.agents.worker import BookingWorker
from shadowbuyer.config import get_settings
from shadowbuyer.models.request import CanonicalRequestContext, TargetRequest
from shadowbuyer.net.headers import DEFAULT_FINGERPRINT
from shadowbuyer.net.renderer import PlaywrightRenderer
from shadowbuyer.net.unlocker import UnlockerClient
from shadowbuyer.storage.evidence import EvidenceManager, sha256_path


DEFAULT_TARGET_URL = (
    "https://www.booking.com/searchresults.html"
    "?ss=Paris&dest_type=city&lang=en-gb"
)


async def smoke_worker() -> None:
    """Run one audit-grade worker capture against Booking.com."""

    settings = get_settings()
    target_url = os.getenv("SMOKE_TARGET_URL", DEFAULT_TARGET_URL)
    experiment_id = f"smoke-worker-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    _assert_unlocker_credentials(settings)

    renderer = PlaywrightRenderer(
        output_root=settings.artifacts_root / "runs",
        timeout_ms=settings.renderer_timeout_ms,
        full_page=True,
        headless=True,
    )
    evidence_manager = EvidenceManager(
        settings.artifacts_root,
        audit_log_path=settings.audit_log_path,
    )

    request_context = CanonicalRequestContext(
        trace_id=str(uuid.uuid4()),
        experiment_id=experiment_id,
        issued_at=datetime.now(timezone.utc),
        fingerprint_profile=DEFAULT_FINGERPRINT,
    )
    request = TargetRequest(
        target_url=target_url,
        task_id=str(uuid.uuid4()),
        experiment_id=experiment_id,
        sample_index=0,
        target_country=os.getenv("SMOKE_COUNTRY", "US"),
        request_context=request_context,
    )

    async with UnlockerClient() as unlocker:
        worker = BookingWorker(
            agent_id="smoke-worker",
            renderer=renderer,
            unlocker=unlocker,
            evidence_manager=evidence_manager,
            request_context=request_context,
        )
        capture = await worker.execute_capture(request)

    screenshot_bytes = capture.screenshot_path.read_bytes()

    assert capture.content_hash, "content_hash must be present after evidence storage"
    assert len(screenshot_bytes) > 0, "screenshot evidence must not be empty"
    assert sha256_path(capture.screenshot_path) == capture.screenshot_sha256
    assert sha256_path(capture.html_path) == capture.html_sha256

    print(
        json.dumps(
            {
                "capture_id": capture.capture_id,
                "status": capture.status.value,
                "content_hash": capture.content_hash,
                "html_sha256": capture.html_sha256,
                "screenshot_sha256": capture.screenshot_sha256,
                "html_path": str(capture.html_path),
                "screenshot_path": str(capture.screenshot_path),
                "screenshot_bytes": len(screenshot_bytes),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


def _assert_unlocker_credentials(settings: object) -> None:
    has_proxy_credentials = bool(
        getattr(settings, "brightdata_username", "")
        and getattr(settings, "brightdata_password", "")
    )
    has_api_key = bool(getattr(settings, "brightdata_api_key", ""))
    if not has_proxy_credentials and not has_api_key:
        raise RuntimeError(
            "Bright Data credentials are required in .env: set either "
            "BRIGHTDATA_API_KEY or BRIGHTDATA_USERNAME/BRIGHTDATA_PASSWORD."
        )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    asyncio.run(smoke_worker())
