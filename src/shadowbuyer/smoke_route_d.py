"""Route D smoke runner: one fetch, one render, one manifest."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from shadowbuyer.models.request import CanonicalRequestContext, WorkerSampleTask
from shadowbuyer.net.headers import DEFAULT_FINGERPRINT
from shadowbuyer.net.unlocker import FetchResult
from shadowbuyer.agents.worker import Worker
from shadowbuyer.storage.evidence import persist_capture, write_manifest


class BrowserBackedFetchClient:
    """Unlocker-compatible client for Route D smoke tests against Booking.com."""

    def __init__(self, timeout_seconds: int = 30) -> None:
        self._timeout_ms = timeout_seconds * 1000

    async def __aenter__(self) -> "BrowserBackedFetchClient":
        return self

    async def __aexit__(self, *_) -> None:
        return None

    async def fetch(
        self,
        url: str,
        canonical_headers: dict[str, str],
        country: str,
    ) -> FetchResult:
        from playwright.async_api import async_playwright

        t0 = time.monotonic()
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=canonical_headers.get("User-Agent"),
                locale=canonical_headers.get("Accept-Language", "en-US").split(",", 1)[0],
                extra_http_headers=canonical_headers,
            )
            page = await context.new_page()
            response = await page.goto(url, wait_until="networkidle", timeout=self._timeout_ms)
            html = (await page.content()).encode("utf-8")
            headers = dict(response.headers) if response else {}
            status = response.status if response else 0
            await context.close()
            await browser.close()

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return FetchResult(
            status_code=status,
            html=html,
            headers_received=headers,
            response_time_ms=elapsed_ms,
        )


async def run_smoke(
    target_url: str = "https://www.booking.com/",
    artifacts_root: Path = Path("F:/booking/artifacts"),
    country: str = "US",
    timeout_ms: int = 30_000,
) -> dict:
    experiment_id = f"route-d-smoke-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    context = CanonicalRequestContext(
        trace_id=str(uuid.uuid4()),
        experiment_id=experiment_id,
        issued_at=datetime.now(timezone.utc),
        fingerprint_profile=DEFAULT_FINGERPRINT,
    )
    task = WorkerSampleTask(
        task_id=str(uuid.uuid4()),
        experiment_id=experiment_id,
        country=country,
        sample_index=0,
        target_url=target_url,
        request_context=context,
    )

    async with BrowserBackedFetchClient(timeout_seconds=max(timeout_ms // 1000, 1)) as fetcher:
        worker = Worker(
            worker_id="route-d-smoke-worker",
            unlocker=fetcher,  # type: ignore[arg-type]
            screenshot_dir=artifacts_root / "runs",
            renderer_timeout_ms=timeout_ms,
        )
        capture = await worker.run(task)

    html_path = persist_capture(capture, artifacts_root)
    manifest_path, manifest_sha256 = write_manifest([capture], [], experiment_id, artifacts_root)

    html_exists = html_path.exists()
    png_exists = capture.screenshot_path.exists()
    html_sha256 = hashlib.sha256(html_path.read_bytes()).hexdigest() if html_exists else ""
    png_sha256 = hashlib.sha256(capture.screenshot_path.read_bytes()).hexdigest() if png_exists else ""

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = manifest["captures"][0]
    assert html_exists, f"missing HTML artifact: {html_path}"
    assert png_exists, f"missing PNG artifact: {capture.screenshot_path}"
    assert html_sha256 == capture.html_sha256 == entry["html_sha256"]
    assert png_sha256 == capture.screenshot_sha256 == entry["screenshot_sha256"]
    assert entry["html_path"] == str(html_path)
    assert entry["screenshot_path"] == str(capture.screenshot_path)

    return {
        "experiment_id": experiment_id,
        "status": capture.status.value,
        "html_path": str(html_path),
        "png_path": str(capture.screenshot_path),
        "manifest_path": str(manifest_path),
        "html_sha256": html_sha256,
        "png_sha256": png_sha256,
        "manifest_sha256": manifest_sha256,
        "render_failure": capture.render_failure,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-url", default="https://www.booking.com/")
    parser.add_argument("--artifacts-root", default="F:/booking/artifacts")
    parser.add_argument("--country", default="US")
    parser.add_argument("--timeout-ms", type=int, default=30_000)
    args = parser.parse_args()

    result = asyncio.run(
        run_smoke(
            target_url=args.target_url,
            artifacts_root=Path(args.artifacts_root),
            country=args.country,
            timeout_ms=args.timeout_ms,
        )
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
