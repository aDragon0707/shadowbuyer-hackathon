"""DOM subtree chunker — extracts and hashes evidence-bearing subtrees."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re

from shadowbuyer.models.capture import DOMSubtreeHashes


# ---------------------------------------------------------------------------
# Subtree selector patterns (CSS-class / data-testid heuristics for Booking)
# These are intentionally conservative — prefer null over wrong extraction.
# ---------------------------------------------------------------------------

EVIDENCE_SELECTORS: dict[str, list[str]] = {
    "price_block": [
        '[data-testid="price-and-discounted-price"]',
        '[data-testid="price-and-discounts"]',
        ".hprt-price",
        '[data-testid="price-block"]',
        '[data-testid="availability-rate-information"]',
    ],
    "room_title_block": [
        '[data-testid="title"]',
        '[data-testid="title-link"]',
        '[data-testid="roomtype-name"]',
        ".hprt-roomtype-name",
        '[data-testid="header-room-type-name"]',
    ],
    "conditions_block": [
        '[data-testid="free-cancellation"]',
        '[data-testid*="cancellation"]',
        '[data-testid="conditions"]',
        ".hprt-policies",
        '[data-testid="cancellation-policy"]',
    ],
    "taxes_fees_block": [
        '[data-testid="taxes-and-charges"]',
        '[data-testid="price-for-x-nights"]',
        '[data-testid="tax-and-fee"]',
        ".prco-pris-taxes",
        '[data-testid="price-breakdown"]',
    ],
    "promotion_block": [
        '[data-testid*="promotion"]',
        '[data-testid*="discount"]',
        '[data-testid*="deal"]',
        '[data-testid*="genius"]',
        ".bui-badge",
        ".geniusbadge",
    ],
}

_SELECTORS = EVIDENCE_SELECTORS
_PRICE_LIKE_RE = re.compile(
    r"(?:US\$|HK\$|S\$|SGD|CNY|USD|EUR|GBP|RMB|[\u20ac\u00a3\u00a5\uffe5$])"
    r"\s*\d{1,3}(?:[,\s]\d{3})*(?:\.\d+)?"
    r"|"
    r"\d{1,3}(?:[,\s]\d{3})*(?:\.\d+)?\s*"
    r"(?:US\$|HK\$|S\$|SGD|CNY|USD|EUR|GBP|RMB|[\u20ac\u00a3\u00a5\uffe5$])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TargetOfferBlock:
    """Conservative result for target-room offer block matching."""

    target_room_title: str | None
    matched_room_title: str | None = None
    offer_block_html: str | None = None
    offer_block_text: str | None = None
    offer_block_sha256: str | None = None
    match_status: str = "not_requested"
    match_strategy: str | None = None
    notes: tuple[str, ...] = ()


def _try_bs4_extract(html: str, selectors: list[str]) -> str | None:
    """Attempt CSS-selector extraction via BeautifulSoup4."""
    try:
        from bs4 import BeautifulSoup  # type: ignore[import]
    except ImportError:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            return el.decode_contents()
    return None


def _try_selectolax_extract(html: str, selectors: list[str]) -> str | None:
    """Attempt CSS-selector extraction via selectolax, the declared parser dependency."""

    try:
        from selectolax.parser import HTMLParser  # type: ignore[import]
    except ImportError:
        return None

    tree = HTMLParser(html)
    for sel in selectors:
        node = tree.css_first(sel)
        if node:
            return node.html
    return None


def _extract_subtree(html: str, selectors: list[str]) -> str | None:
    """Return the first matching evidence subtree."""

    return _try_bs4_extract(html, selectors) or _try_selectolax_extract(html, selectors)


def extract_target_offer_block(
    html: str,
    target_room_title: str | None,
) -> TargetOfferBlock:
    """Return the smallest confident block for a target room/rate offer.

    This function intentionally prefers a null match over a broad page-level
    block. When it cannot find a subtree that contains both the target room
    title and an explicit price token, extraction must not fall back to the
    first page price for same-offer analysis.
    """

    target = " ".join((target_room_title or "").split())
    if not target:
        return TargetOfferBlock(target_room_title=None)

    try:
        from bs4 import BeautifulSoup  # type: ignore[import]
    except ImportError:
        return TargetOfferBlock(
            target_room_title=target,
            match_status="target_offer_block_not_found",
            notes=("beautifulsoup_unavailable",),
        )

    soup = BeautifulSoup(html, "html.parser")
    title_nodes = _find_room_title_nodes(soup, target)
    if not title_nodes:
        return TargetOfferBlock(
            target_room_title=target,
            match_status="target_room_not_found",
            notes=("target room title was not visible in parsable HTML",),
        )

    candidates: list[tuple[int, int, object, object, str]] = []
    for title_node, strategy in title_nodes:
        for ancestor_depth, ancestor in enumerate(_iter_offer_ancestors(title_node)):
            text = _node_text(ancestor)
            if not text or not _contains_target(text, target):
                continue
            if not _PRICE_LIKE_RE.search(text):
                continue
            if _is_page_scale_node(ancestor, text):
                continue
            candidates.append((len(text), ancestor_depth, ancestor, title_node, strategy))

    if not candidates:
        return TargetOfferBlock(
            target_room_title=target,
            matched_room_title=_node_text(title_nodes[0][0]),
            match_status="target_offer_block_not_found",
            notes=(
                "target room title was found, but no bounded ancestor also "
                "contained an explicit price token",
            ),
        )

    _, _, block_node, title_node, strategy = min(candidates, key=lambda item: (item[0], item[1]))
    block_html = _node_html(block_node)
    block_text = _node_text(block_node)
    block_sha = _sha256(block_html) if block_html else None
    return TargetOfferBlock(
        target_room_title=target,
        matched_room_title=_node_text(title_node),
        offer_block_html=block_html,
        offer_block_text=block_text,
        offer_block_sha256=block_sha,
        match_status="matched",
        match_strategy=strategy,
    )


def _try_bs4_text(html: str, selectors: list[str]) -> str | None:
    """Attempt text extraction via BeautifulSoup4."""

    try:
        from bs4 import BeautifulSoup  # type: ignore[import]
    except ImportError:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(" ", strip=True)
            return text or None
    return None


def _try_selectolax_text(html: str, selectors: list[str]) -> str | None:
    """Attempt text extraction via selectolax."""

    try:
        from selectolax.parser import HTMLParser  # type: ignore[import]
    except ImportError:
        return None

    tree = HTMLParser(html)
    for sel in selectors:
        node = tree.css_first(sel)
        if node:
            text = " ".join(node.text().split())
            return text or None
    return None


def _find_room_title_nodes(soup: object, target_room_title: str) -> list[tuple[object, str]]:
    title_nodes: list[tuple[object, str]] = []
    seen: set[int] = set()

    selectors = [
        *EVIDENCE_SELECTORS["room_title_block"],
        '[data-testid*="room"]',
        '[class*="room"]',
        '[id*="room"]',
    ]
    for selector in selectors:
        try:
            nodes = soup.select(selector)  # type: ignore[attr-defined]
        except Exception:
            continue
        for node in nodes:
            if _node_id(node) in seen:
                continue
            text = _node_text(node)
            if _contains_target(text, target_room_title):
                title_nodes.append((node, f"room_title_selector:{selector}"))
                seen.add(_node_id(node))

    if title_nodes:
        return title_nodes

    try:
        all_nodes = soup.find_all(True)  # type: ignore[attr-defined]
    except Exception:
        return []

    for node in all_nodes:
        if _node_id(node) in seen:
            continue
        name = str(getattr(node, "name", "")).lower()
        if name in {"script", "style", "noscript", "html", "body"}:
            continue
        text = _node_text(node)
        if _contains_target(text, target_room_title) and len(text) <= 500:
            title_nodes.append((node, "text_search"))
            seen.add(_node_id(node))
    return title_nodes


def _iter_offer_ancestors(node: object) -> list[object]:
    ancestors: list[object] = []
    current: object | None = node
    while current is not None:
        name = str(getattr(current, "name", "")).lower()
        if name in {"html", "[document]"}:
            break
        ancestors.append(current)
        if name == "body":
            break
        current = getattr(current, "parent", None)
    return ancestors


def _node_text(node: object) -> str:
    get_text = getattr(node, "get_text", None)
    if callable(get_text):
        return " ".join(str(get_text(" ", strip=True)).split())
    return " ".join(str(node).split())


def _node_html(node: object) -> str:
    try:
        return str(node)
    except Exception:
        return ""


def _node_id(node: object) -> int:
    return id(node)


def _contains_target(text: str, target_room_title: str) -> bool:
    return _normalize_for_match(target_room_title) in _normalize_for_match(text)


def _normalize_for_match(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _is_page_scale_node(node: object, text: str) -> bool:
    name = str(getattr(node, "name", "")).lower()
    if name in {"body", "main"}:
        return True
    return len(text) > 12_000


def extract_evidence_subtrees(html: str) -> dict[str, str | None]:
    """Return evidence-bearing subtree markup by canonical field name."""

    return {
        field: _extract_subtree(html, selectors)
        for field, selectors in _SELECTORS.items()
    }


def extract_evidence_texts(html: str) -> dict[str, str | None]:
    """Return text from evidence-bearing subtrees by canonical field name."""

    return {
        field: _try_bs4_text(html, selectors) or _try_selectolax_text(html, selectors)
        for field, selectors in _SELECTORS.items()
    }


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def extract_subtree_hashes(html: str) -> DOMSubtreeHashes:
    """Extract evidence-bearing subtrees and return structural hashes.

    Uses BeautifulSoup4 when available; returns None fields otherwise.
    Does NOT use naive whole-document string hash.
    """
    field_hashes: dict[str, str | None] = {}
    for field, subtree in extract_evidence_subtrees(html).items():
        field_hashes[field] = _sha256(subtree) if subtree else None

    # Composite: SHA-256 of sorted non-null hashes
    non_null = sorted(v for v in field_hashes.values() if v)
    composite = _sha256("|".join(non_null)) if non_null else None

    return DOMSubtreeHashes(
        offer_block=None,
        price_block=field_hashes.get("price_block"),
        room_title_block=field_hashes.get("room_title_block"),
        conditions_block=field_hashes.get("conditions_block"),
        taxes_fees_block=field_hashes.get("taxes_fees_block"),
        promotion_block=field_hashes.get("promotion_block"),
        composite=composite,
    )
