"""Playwright renderer for UI automation regression tests.

Given a test URL, this module opens the page in headless Chromium, waits for
``domcontentloaded``, saves the rendered screenshot and DOM HTML, computes
SHA-256 hashes, and returns the first-stage CaptureResult contract.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlparse

from shadowbuyer.models.capture import CaptureResult, CaptureStatus, compute_content_hash
from shadowbuyer.models.request import CanonicalRequestContext
from shadowbuyer.net.headers import build_headers
from shadowbuyer.rag.chunker import extract_subtree_hashes

logger = logging.getLogger(__name__)

_BLOCKED_RESOURCE_TYPES = frozenset(
    {
        "font",
        "image",
        "media",
        "stylesheet",
    }
)
_BLOCKED_EXTENSIONS = frozenset(
    {
        ".css",
        ".gif",
        ".jpeg",
        ".jpg",
        ".png",
        ".svg",
        ".webp",
        ".woff",
        ".woff2",
    }
)
_TRACKER_PATTERNS = frozenset(
    {
        "/ads",
        "/analytics",
        "/beacon",
        "/pixel",
        "adservice",
        "adsystem",
        "amplitude",
        "app-measurement",
        "criteo",
        "datadog",
        "doubleclick",
        "facebook.net",
        "google-analytics",
        "googletagmanager",
        "hotjar",
        "mparticle",
        "newrelic",
        "optimizely",
        "segment.",
        "sentry",
        "tracker",
        "tracking",
    }
)


class RenderResult(NamedTuple):
    """Rendered screenshot artifact returned by HTML-based rendering."""

    screenshot_path: Path
    screenshot_sha256: str
    target_block_screenshot_path: Path | None = None
    target_block_screenshot_sha256: str | None = None


class PlaywrightRenderer:
    """Headless Playwright controller for UI regression capture."""

    def __init__(
        self,
        output_root: Path,
        *,
        timeout_ms: int = 30_000,
        full_page: bool = True,
        headless: bool = True,
    ) -> None:
        self.output_root = output_root
        self.timeout_ms = timeout_ms
        self.full_page = full_page
        self.headless = headless

    async def capture(
        self,
        *,
        target_url: str,
        request_context: CanonicalRequestContext,
        country: str,
        sample_index: int,
        capture_id: str | None = None,
    ) -> CaptureResult:
        """Render one URL and persist screenshot + DOM HTML."""

        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError(
                "playwright is required: pip install playwright && playwright install chromium"
            ) from exc

        capture_id = capture_id or str(uuid.uuid4())
        country = country.strip().upper()

        output_dir = self.output_root / request_context.experiment_id / country
        output_dir.mkdir(parents=True, exist_ok=True)

        html_path = output_dir / f"{capture_id}.html"
        screenshot_path = output_dir / f"{capture_id}.png"

        if html_path.exists() or screenshot_path.exists():
            raise FileExistsError(f"refusing to overwrite existing capture artifacts: {capture_id}")

        headers_sent = build_headers(request_context.fingerprint_profile)
        profile = request_context.fingerprint_profile

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent=profile.user_agent,
                locale=_locale_from_accept_language(profile.accept_language),
                extra_http_headers=_playwright_headers(headers_sent),
            )
            await context.route("**/*", _route_nonessential_resource)
            page = await context.new_page()

            try:
                response = await page.goto(
                    target_url,
                    wait_until="domcontentloaded",
                    timeout=self.timeout_ms,
                )

                html_text = await page.content()
                html_bytes = html_text.encode("utf-8")

                html_path.write_bytes(html_bytes)

                await page.screenshot(
                    path=str(screenshot_path),
                    full_page=self.full_page,
                )

                if not screenshot_path.exists():
                    raise RuntimeError("screenshot was not written")

                http_status = response.status if response else None
            finally:
                await context.close()
                await browser.close()

        html_sha256 = _sha256_bytes(html_bytes)
        screenshot_sha256 = _sha256_path(screenshot_path)

        return CaptureResult(
            capture_id=capture_id,
            experiment_id=request_context.experiment_id,
            country=country,
            sample_index=sample_index,
            target_url=target_url,
            html_path=html_path,
            screenshot_path=screenshot_path,
            html_sha256=html_sha256,
            screenshot_sha256=screenshot_sha256,
            content_hash=compute_content_hash(html_sha256, screenshot_sha256),
            dom_subtree_hashes=extract_subtree_hashes(html_text),
            headers_sent=headers_sent,
            trace_id=request_context.trace_id,
            status=_status_from_http(http_status),
        )

    async def render_html(
        self,
        *,
        html: str,
        target_url: str,
        request_context: CanonicalRequestContext,
        country: str,
        sample_index: int,
        capture_id: str,
        wait_until: str = "domcontentloaded",
        target_room_title: str | None = None,
    ) -> RenderResult:
        """Render supplied DOM HTML to a screenshot using a bounded lifecycle anchor."""

        if wait_until != "domcontentloaded":
            raise ValueError("Booking audit rendering must use wait_until='domcontentloaded'")

        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError(
                "playwright is required: pip install playwright && playwright install chromium"
            ) from exc

        country = country.strip().upper()
        output_dir = self.output_root / request_context.experiment_id / country
        output_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path = output_dir / f"{capture_id}.png"
        target_block_screenshot_path = (
            output_dir / f"{capture_id}.target_block.png"
            if target_room_title
            else None
        )
        if screenshot_path.exists():
            raise FileExistsError(f"refusing to overwrite screenshot artifact: {screenshot_path}")
        if target_block_screenshot_path and target_block_screenshot_path.exists():
            raise FileExistsError(
                f"refusing to overwrite target-block crop artifact: {target_block_screenshot_path}"
            )

        headers_sent = build_headers(request_context.fingerprint_profile)
        profile = request_context.fingerprint_profile

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent=profile.user_agent,
                locale=_locale_from_accept_language(profile.accept_language),
                extra_http_headers=_playwright_headers(headers_sent),
            )
            await context.route("**/*", _route_nonessential_resource)
            page = await context.new_page()
            try:
                await page.set_content(
                    html,
                    wait_until=wait_until,
                    timeout=self.timeout_ms,
                )
                await page.screenshot(
                    path=str(screenshot_path),
                    full_page=self.full_page,
                )
                if target_block_screenshot_path:
                    try:
                        crop_locator = await _mark_target_offer_block(
                            page,
                            target_room_title,
                        )
                        if crop_locator:
                            await page.locator(crop_locator).screenshot(
                                path=str(target_block_screenshot_path),
                            )
                    except Exception as exc:
                        logger.warning(
                            "Target-block crop was not written for %s: %s",
                            capture_id,
                            exc,
                        )
            finally:
                await context.close()
                await browser.close()

        if not screenshot_path.exists():
            raise RuntimeError("screenshot was not written")

        _ = target_url, sample_index
        return RenderResult(
            screenshot_path=screenshot_path,
            screenshot_sha256=_sha256_path(screenshot_path),
            target_block_screenshot_path=(
                target_block_screenshot_path
                if target_block_screenshot_path and target_block_screenshot_path.exists()
                else None
            ),
            target_block_screenshot_sha256=(
                _sha256_path(target_block_screenshot_path)
                if target_block_screenshot_path and target_block_screenshot_path.exists()
                else None
            ),
        )


async def capture_url(
    *,
    target_url: str,
    output_root: Path,
    request_context: CanonicalRequestContext,
    country: str,
    sample_index: int,
    timeout_ms: int = 30_000,
    full_page: bool = True,
    capture_id: str | None = None,
) -> CaptureResult:
    """Convenience function for one-shot UI automation capture."""

    renderer = PlaywrightRenderer(
        output_root=output_root,
        timeout_ms=timeout_ms,
        full_page=full_page,
    )
    return await renderer.capture(
        target_url=target_url,
        request_context=request_context,
        country=country,
        sample_index=sample_index,
        capture_id=capture_id,
    )


def _locale_from_accept_language(accept_language: str) -> str:
    return accept_language.split(",", 1)[0].strip() or "en-US"


def _playwright_headers(headers: dict[str, str]) -> dict[str, str]:
    return {
        key: value
        for key, value in headers.items()
        if key.lower() != "user-agent"
    }


async def _route_nonessential_resource(route: object) -> None:
    request = route.request
    if _should_abort_resource(request.url, request.resource_type):
        await route.abort()
        return
    await route.continue_()


def _should_abort_resource(url: str, resource_type: str) -> bool:
    if resource_type in _BLOCKED_RESOURCE_TYPES:
        return True

    parsed = urlparse(url)
    lowered_url = url.lower()
    lowered_path = parsed.path.lower()

    if any(lowered_path.endswith(extension) for extension in _BLOCKED_EXTENSIONS):
        return True

    return any(pattern in lowered_url for pattern in _TRACKER_PATTERNS)


def _status_from_http(http_status: int | None) -> CaptureStatus:
    if http_status is None:
        return CaptureStatus.FETCH_ERROR
    if http_status == 403:
        return CaptureStatus.BLOCKED
    if http_status >= 400:
        return CaptureStatus.FETCH_ERROR
    return CaptureStatus.SUCCESS


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_path(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


async def _mark_target_offer_block(page: object, target_room_title: str | None) -> str | None:
    """Mark the smallest visible target-title ancestor with a price token."""

    target = " ".join((target_room_title or "").split())
    if not target:
        return None

    marked = await page.evaluate(
        """
        (target) => {
          const normalize = (value) => String(value || '')
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, ' ')
            .trim();
          const wanted = normalize(target);
          const priceRe = /(US\\$|HK\\$|S\\$|SGD|CNY|USD|EUR|GBP|RMB|[€£¥￥$])\\s*\\d|\\d[\\d,\\s.]*\\s*(US\\$|HK\\$|S\\$|SGD|CNY|USD|EUR|GBP|RMB|[€£¥￥$])/i;
          const nodes = Array.from(document.querySelectorAll('body *'));
          const titleNodes = nodes.filter((node) => {
            const text = normalize(node.innerText || node.textContent || '');
            return text.includes(wanted) && text.length <= 500;
          });
          const candidates = [];
          for (const titleNode of titleNodes) {
            let current = titleNode;
            let depth = 0;
            while (current && current !== document.documentElement) {
              const text = current.innerText || current.textContent || '';
              const normalized = normalize(text);
              const rect = current.getBoundingClientRect();
              if (
                normalized.includes(wanted) &&
                priceRe.test(text) &&
                rect.width > 20 &&
                rect.height > 20 &&
                text.length < 12000 &&
                current.tagName.toLowerCase() !== 'body'
              ) {
                candidates.push({node: current, textLength: text.length, depth});
              }
              current = current.parentElement;
              depth += 1;
            }
          }
          candidates.sort((a, b) => a.textLength - b.textLength || a.depth - b.depth);
          if (!candidates.length) {
            return false;
          }
          candidates[0].node.setAttribute('data-shadowbuyer-target-offer-crop', 'true');
          return true;
        }
        """,
        target,
    )
    if not marked:
        return None
    return '[data-shadowbuyer-target-offer-crop="true"]'
