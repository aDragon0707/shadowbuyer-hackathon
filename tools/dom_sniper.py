"""Route D DOM sniper for inspecting Booking page fragments.

This diagnostic tool is intentionally separate from the audit pipeline. It
helps identify evidence-bearing DOM subtrees before ExtractionReviewer logic is
implemented, without storing or labeling samples as audit evidence.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright


DEFAULT_PRICE_SELECTORS = [
    '[data-testid*="price" i]',
    '[aria-label*="price" i]',
    '[class*="price" i]',
    '[id*="price" i]',
    'text=/price/i',
]


@dataclass(frozen=True)
class Snippet:
    """A printable HTML snippet with basic source context."""

    selector: str
    index: int
    html: str


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the diagnostic probe."""

    parser = argparse.ArgumentParser(
        description="Inspect Booking DOM fragments with a lightweight Playwright probe."
    )
    parser.add_argument("--url", required=True, help="Booking URL to inspect.")
    parser.add_argument(
        "--selector",
        default=None,
        help="Optional CSS selector to inspect. Prints the node and parent context.",
    )
    return parser.parse_args()


def clip_around(needle: str, haystack: str, radius: int = 500) -> str:
    """Return a slice around needle within haystack, with radius chars on both sides."""

    position = haystack.find(needle)
    if position < 0:
        return haystack[: radius * 2]
    start = max(0, position - radius)
    end = min(len(haystack), position + len(needle) + radius)
    return haystack[start:end]


async def snippet_for_selector(selector: str, url: str) -> list[Snippet]:
    """Open a page and return snippets for selector matches."""

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=45_000)

            locator = page.locator(selector)
            count = await locator.count()
            snippets: list[Snippet] = []
            for index in range(min(count, 10)):
                node = locator.nth(index)
                node_html = await node.evaluate("el => el.outerHTML")
                parent_html = await node.evaluate(
                    "el => el.parentElement ? el.parentElement.outerHTML : el.outerHTML"
                )
                snippets.append(
                    Snippet(
                        selector=selector,
                        index=index,
                        html=clip_around(node_html, parent_html),
                    )
                )
            return snippets
        finally:
            await browser.close()


async def snippet_for_price_candidates(url: str) -> list[Snippet]:
    """Find likely price-bearing nodes and return their HTML structures."""

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=45_000)

            snippets: list[Snippet] = []
            for selector in DEFAULT_PRICE_SELECTORS:
                locator = page.locator(selector)
                try:
                    count = await locator.count()
                except PlaywrightTimeoutError:
                    continue

                for index in range(min(count, 5)):
                    node = locator.nth(index)
                    try:
                        html = await node.evaluate("el => el.outerHTML")
                    except Exception:
                        continue
                    snippets.append(Snippet(selector=selector, index=index, html=html))

                if snippets:
                    break
            return snippets
        finally:
            await browser.close()


def print_snippets(snippets: list[Snippet]) -> None:
    """Print snippets in a grep-friendly terminal format."""

    if not snippets:
        print("No matching DOM nodes found.")
        return

    for snippet in snippets:
        print("=" * 88)
        print(f"selector: {snippet.selector}")
        print(f"match_index: {snippet.index}")
        print("-" * 88)
        print(snippet.html)


async def main() -> None:
    """Run the DOM sniper and print matching snippets."""

    args = parse_args()
    if args.selector:
        snippets = await snippet_for_selector(args.selector, args.url)
    else:
        snippets = await snippet_for_price_candidates(args.url)
    print_snippets(snippets)


if __name__ == "__main__":
    asyncio.run(main())
