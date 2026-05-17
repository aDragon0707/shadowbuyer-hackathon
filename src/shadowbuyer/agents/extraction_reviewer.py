"""ExtractionReviewer - HTML parsing, subtree hashing, lineage-safe extraction."""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from shadowbuyer.agents.base import BaseAgent
from shadowbuyer.models.capture import (
    CaptureResult,
    CaptureStatus,
    DOMSubtreeHashes,
    RawCapture,
    compute_content_hash,
)
from shadowbuyer.models.extraction import (
    ConditionsEvidence,
    ExtractedData,
    ExtractionResult,
    OfferBlockEvidence,
    PriceEvidence,
)
from shadowbuyer.rag.chunker import (
    TargetOfferBlock,
    extract_evidence_texts,
    extract_subtree_hashes,
    extract_target_offer_block,
)
from shadowbuyer.stats.fx import normalize_currency_code, normalize_price_to_usd

logger = logging.getLogger(__name__)

CaptureLike = RawCapture | CaptureResult

_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")
_CURRENCY_PATTERN = (
    r"US\$|HK\$|S\$|SGD|CNY|USD|EUR|GBP|RMB|[\u20ac\u00a3\u00a5\uffe5$]"
)
_AMOUNT_PATTERN = r"\d{1,3}(?:[,\s]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_PRICE_RE = re.compile(
    rf"(?P<currency>{_CURRENCY_PATTERN})\s*(?P<amount>{_AMOUNT_PATTERN})"
    rf"|(?P<amount_alt>{_AMOUNT_PATTERN})\s*(?P<currency_alt>{_CURRENCY_PATTERN})",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\u3002\uff01\uff1f])\s+|\n+| {2,}|\s+[|]\s+")
_PROMOTION_MARKERS = (
    "discount",
    "deal",
    "genius",
    "member only",
    "member-only",
    "member price",
    "mobile-only",
    "promo",
    "promotion",
    "save",
    "secret deal",
    "special offer",
)
_CONDITION_MARKERS = (
    "breakfast included",
    "cancel",
    "cancellation",
    "free cancellation",
    "non refundable",
    "non-refundable",
    "no prepayment",
    "pay at the property",
    "payment",
    "prepayment",
    "refund",
)


class ExtractionReviewer(BaseAgent):
    """Convert captured HTML evidence into traceable ExtractionResult records."""

    def __init__(
        self,
        reviewer_id: str,
        llm_model: str | None = None,
        llm_api_key: str = "",
        llm_base_url: str = "https://lanyiapi.com",
        llm_max_tokens: int = 512,
        use_screenshot: bool = True,
        target_room_title: str | None = None,
    ) -> None:
        super().__init__(reviewer_id)
        self._llm_model = llm_model
        self._llm_api_key = llm_api_key
        self._llm_base_url = llm_base_url
        self._llm_max_tokens = llm_max_tokens
        self._use_screenshot = use_screenshot
        self._target_room_title = _clean_text(target_room_title)

    async def extract(self, capture: CaptureLike) -> ExtractionResult:
        """Extract one capture into the strict ExtractionResult contract."""

        # CEO 学习点：Reviewer 第一件事不是抽价格，而是确认 HTML + screenshot 是否干净。
        # 不干净的样本仍会输出 ExtractionResult，但价格字段保持 null。
        status = _capture_status(capture)
        clean_evidence, gate_notes = _clean_evidence_gate(capture, status)
        html_text = _capture_html(capture)
        dom_hashes = (
            extract_subtree_hashes(html_text)
            if clean_evidence
            else DOMSubtreeHashes()
        )
        offer_block = _offer_block_not_requested(self._target_room_title)
        extraction_html = html_text
        texts = extract_evidence_texts(html_text) if clean_evidence else {}
        content_hash = _capture_content_hash(capture) if clean_evidence else None
        notes: list[str] = [
            "rule_based_extraction",
            "llm_interface_reserved",
        ]
        notes.extend(gate_notes)

        if clean_evidence and self._target_room_title:
            offer_block = extract_target_offer_block(html_text, self._target_room_title)
            notes.append(
                f"target_offer_block_status={offer_block.match_status}"
            )
            if offer_block.match_strategy:
                notes.append(f"target_offer_block_strategy={offer_block.match_strategy}")
            notes.extend(f"target_offer_block_note:{note}" for note in offer_block.notes)

            if offer_block.match_status == "matched" and offer_block.offer_block_html:
                extraction_html = offer_block.offer_block_html
                texts = extract_evidence_texts(extraction_html)
                block_hashes = extract_subtree_hashes(extraction_html)
                dom_hashes = block_hashes.model_copy(
                    update={
                        "offer_block": offer_block.offer_block_sha256,
                        "composite": _target_offer_composite(
                            offer_block.offer_block_sha256,
                            block_hashes,
                        ),
                    }
                )
            else:
                extraction_html = ""
                texts = {}
                dom_hashes = DOMSubtreeHashes(
                    offer_block=offer_block.offer_block_sha256
                )

        source_hash, source_hash_kind = _select_source_hash(
            dom_hashes,
            content_hash,
            getattr(capture, "html_sha256", None),
            html_text,
        )

        if not clean_evidence:
            price_raw = None
            currency = None
            amount = None
            raw_currency = None
            raw_price = None
            normalized_usd_price = None
            price_basis = None
            taxes_included = None
            taxes_fees_texts = []
            included_mandatory_fees_raw = None
            included_mandatory_fees_usd = None
            excluded_mandatory_fees_raw = None
            excluded_mandatory_fees_usd = None
            gross_price_raw_estimate = None
            gross_price_usd_estimate = None
            tax_fee_adjustment_note = None
            base_price_raw_estimate = None
            base_price_usd_estimate = None
            base_price_adjustment_note = None
            cancellation_policy = None
            breakfast_included = None
            condition_texts = []
            promotion_label = None
            promotion_texts = []
            room_title = None
        else:
            price_raw, currency, amount = _extract_price(texts, extraction_html)
            raw_currency = normalize_currency_code(currency)
            raw_price = amount
            normalized_usd_price = normalize_price_to_usd(raw_currency, raw_price)
            price_basis = _extract_price_basis(texts, extraction_html, price_raw)
            taxes_included = _extract_taxes_included(texts, extraction_html)
            taxes_fees_texts = _extract_taxes_fees_texts(texts, extraction_html)
            included_tax_fee_adjustment = _extract_included_tax_fee_adjustment(
                texts,
                extraction_html,
                taxes_fees_texts,
                raw_currency,
                raw_price,
            )
            included_mandatory_fees_raw = included_tax_fee_adjustment[
                "included_mandatory_fees_raw"
            ]
            included_mandatory_fees_usd = included_tax_fee_adjustment[
                "included_mandatory_fees_usd"
            ]
            tax_fee_adjustment = _extract_tax_fee_adjustment(
                texts,
                extraction_html,
                taxes_fees_texts,
                raw_currency,
                raw_price,
                taxes_included,
            )
            excluded_mandatory_fees_raw = tax_fee_adjustment[
                "excluded_mandatory_fees_raw"
            ]
            excluded_mandatory_fees_usd = tax_fee_adjustment[
                "excluded_mandatory_fees_usd"
            ]
            gross_price_raw_estimate = tax_fee_adjustment[
                "gross_price_raw_estimate"
            ]
            gross_price_usd_estimate = tax_fee_adjustment[
                "gross_price_usd_estimate"
            ]
            tax_fee_adjustment_note = tax_fee_adjustment[
                "tax_fee_adjustment_note"
            ]
            base_price_adjustment = _extract_base_price_estimate(
                texts,
                extraction_html,
                taxes_fees_texts,
                raw_currency,
                raw_price,
                taxes_included,
                included_mandatory_fees_raw,
                included_tax_fee_adjustment["included_tax_fee_adjustment_note"],
            )
            base_price_raw_estimate = base_price_adjustment[
                "base_price_raw_estimate"
            ]
            base_price_usd_estimate = base_price_adjustment[
                "base_price_usd_estimate"
            ]
            base_price_adjustment_note = base_price_adjustment[
                "base_price_adjustment_note"
            ]
            condition_texts = _extract_condition_texts(texts, extraction_html)
            cancellation_policy = _extract_cancellation_policy(texts, extraction_html)
            breakfast_included = _extract_breakfast_included(texts, extraction_html)
            promotion_texts = _extract_promotion_texts(texts, extraction_html)
            promotion_label = _extract_promotion_label(texts, extraction_html)
            room_title = _clean_text(texts.get("room_title_block"))
            if offer_block.matched_room_title:
                room_title = offer_block.matched_room_title
            if dom_hashes.price_block:
                notes.append(f"price_dom_hash={dom_hashes.price_block}")
            else:
                notes.append("price_dom_hash_missing")
            if dom_hashes.offer_block:
                notes.append(f"offer_block_dom_hash={dom_hashes.offer_block}")
            if amount is None:
                notes.append("price_not_found")
            elif normalized_usd_price is None:
                notes.append(f"normalized_usd_price_missing:currency={currency}")
            else:
                notes.append(f"normalized_usd_price_basis={raw_currency}")
            if promotion_texts:
                notes.append(f"promotion_text_count={len(promotion_texts)}")
            if condition_texts:
                notes.append(f"condition_text_count={len(condition_texts)}")
            if tax_fee_adjustment_note:
                notes.append(f"tax_fee_adjustment:{tax_fee_adjustment_note}")
            included_note = included_tax_fee_adjustment[
                "included_tax_fee_adjustment_note"
            ]
            if included_note:
                notes.append(f"included_tax_fee_adjustment:{included_note}")
            if base_price_adjustment_note:
                notes.append(f"base_price_adjustment:{base_price_adjustment_note}")
            if getattr(capture, "target_block_screenshot_path", None):
                notes.append("target_block_visual_qa_crop_present")
            elif self._target_room_title:
                notes.append("target_block_visual_qa_crop_missing")

        return ExtractionResult(
            extraction_id=str(uuid.uuid4()),
            capture_id=capture.capture_id,
            experiment_id=capture.experiment_id,
            proxy_country=capture.country,
            target_region=getattr(capture, "target_region", None),
            target_postal_code=getattr(capture, "target_postal_code", None),
            audit_group_key=getattr(capture, "audit_group_key", None),
            sample_index=capture.sample_index,
            price_value=amount,
            currency=currency,
            raw_currency=raw_currency,
            raw_price=raw_price,
            normalized_usd_price=normalized_usd_price,
            price_raw_text=price_raw,
            price_basis=price_basis,
            taxes_included=taxes_included,
            taxes_fees_texts=taxes_fees_texts,
            included_mandatory_fees_raw=included_mandatory_fees_raw,
            included_mandatory_fees_usd=included_mandatory_fees_usd,
            excluded_mandatory_fees_raw=excluded_mandatory_fees_raw,
            excluded_mandatory_fees_usd=excluded_mandatory_fees_usd,
            gross_price_raw_estimate=gross_price_raw_estimate,
            gross_price_usd_estimate=gross_price_usd_estimate,
            tax_fee_adjustment_note=tax_fee_adjustment_note,
            base_price_raw_estimate=base_price_raw_estimate,
            base_price_usd_estimate=base_price_usd_estimate,
            base_price_adjustment_note=base_price_adjustment_note,
            cancellation_policy=cancellation_policy,
            breakfast_included=breakfast_included,
            condition_texts=condition_texts,
            promotion_label=promotion_label,
            promotion_texts=promotion_texts,
            room_title=room_title,
            extracted_data=ExtractedData(
                price=PriceEvidence(
                    raw_text=price_raw,
                    currency=currency,
                    amount=amount,
                    raw_currency=raw_currency,
                    raw_price=raw_price,
                    normalized_usd_price=normalized_usd_price,
                    per_night=(price_basis == "per_night"),
                    price_basis=price_basis,
                    taxes_included=taxes_included,
                    taxes_fees_texts=taxes_fees_texts,
                    included_mandatory_fees_raw=included_mandatory_fees_raw,
                    included_mandatory_fees_usd=included_mandatory_fees_usd,
                    excluded_mandatory_fees_raw=excluded_mandatory_fees_raw,
                    excluded_mandatory_fees_usd=excluded_mandatory_fees_usd,
                    gross_price_raw_estimate=gross_price_raw_estimate,
                    gross_price_usd_estimate=gross_price_usd_estimate,
                    tax_fee_adjustment_note=tax_fee_adjustment_note,
                    base_price_raw_estimate=base_price_raw_estimate,
                    base_price_usd_estimate=base_price_usd_estimate,
                    base_price_adjustment_note=base_price_adjustment_note,
                ),
                conditions=ConditionsEvidence(
                    cancellation_policy=cancellation_policy,
                    condition_texts=condition_texts,
                    breakfast_included=breakfast_included,
                    promotion_label=promotion_label,
                    promotion_texts=promotion_texts,
                ),
                room_title=room_title,
                offer_block=OfferBlockEvidence(
                    target_room_title=offer_block.target_room_title,
                    matched_room_title=offer_block.matched_room_title,
                    offer_block_text=offer_block.offer_block_text,
                    offer_block_sha256=offer_block.offer_block_sha256,
                    match_status=offer_block.match_status,
                    match_strategy=offer_block.match_strategy,
                ),
            ),
            target_room_title=offer_block.target_room_title,
            matched_room_title=offer_block.matched_room_title,
            offer_block_text=offer_block.offer_block_text,
            offer_block_sha256=offer_block.offer_block_sha256,
            offer_block_match_status=offer_block.match_status,
            offer_block_match_strategy=offer_block.match_strategy,
            source_hash=source_hash,
            source_hash_kind=source_hash_kind,
            content_hash=content_hash,
            html_sha256=_sha_or_none(getattr(capture, "html_sha256", None)),
            screenshot_sha256=_sha_or_none(getattr(capture, "screenshot_sha256", None)),
            screenshot_path=getattr(capture, "screenshot_path", None),
            target_block_screenshot_sha256=_sha_or_none(
                getattr(capture, "target_block_screenshot_sha256", None)
            ),
            target_block_screenshot_path=getattr(
                capture,
                "target_block_screenshot_path",
                None,
            ),
            dom_subtree_hashes=dom_hashes,
            extracted_at=datetime.now(timezone.utc),
            extraction_note="; ".join(notes),
        )

    async def run(  # type: ignore[override]
        self,
        captures: list[CaptureLike],
    ) -> list[ExtractionResult]:
        """Return one ExtractionResult per capture without silently dropping failures."""

        results: list[ExtractionResult] = []
        representative_by_hash: dict[str, str] = {}

        for capture in captures:
            result = await self.extract(capture)
            if result.source_hash_kind.startswith("dom_"):
                representative = representative_by_hash.setdefault(
                    result.source_hash,
                    result.capture_id,
                )
                if representative != result.capture_id:
                    result.extraction_note = (
                        f"{result.extraction_note}; dedup_match:rep={representative}"
                    )
            results.append(result)

        logger.info("ExtractionReviewer produced %d extraction result(s)", len(results))
        return results


def _capture_html(capture: CaptureLike) -> str:
    if isinstance(capture, RawCapture):
        return capture.html_bytes.decode("utf-8", errors="replace")

    try:
        return Path(capture.html_path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning("HTML artifact unavailable for capture %s: %s", capture.capture_id, exc)
        return ""


def _capture_status(capture: CaptureLike) -> CaptureStatus:
    status = getattr(capture, "status", CaptureStatus.SUCCESS)
    if isinstance(status, CaptureStatus):
        return status
    return CaptureStatus(str(status))


def _capture_content_hash(capture: CaptureLike) -> str | None:
    existing = getattr(capture, "content_hash", None)
    if _is_sha(existing):
        return str(existing).lower()

    html_sha = getattr(capture, "html_sha256", None)
    screenshot_sha = getattr(capture, "screenshot_sha256", None)
    if _is_sha(html_sha) and _is_sha(screenshot_sha):
        return compute_content_hash(str(html_sha), str(screenshot_sha))
    return None


def _offer_block_not_requested(target_room_title: str | None) -> TargetOfferBlock:
    return TargetOfferBlock(
        target_room_title=target_room_title,
        match_status="not_requested" if target_room_title is None else "not_evaluated",
    )


def _target_offer_composite(
    offer_block_sha256: str | None,
    dom_hashes: DOMSubtreeHashes,
) -> str | None:
    non_null = sorted(
        value
        for value in [
            offer_block_sha256,
            dom_hashes.price_block,
            dom_hashes.room_title_block,
            dom_hashes.conditions_block,
            dom_hashes.taxes_fees_block,
            dom_hashes.promotion_block,
        ]
        if value
    )
    if not non_null:
        return None
    return hashlib.sha256("|".join(non_null).encode("utf-8")).hexdigest()


def _clean_evidence_gate(
    capture: CaptureLike,
    status: CaptureStatus,
) -> tuple[bool, list[str]]:
    """Return whether capture is eligible for extraction into price evidence."""

    failures: list[str] = []
    if status != CaptureStatus.SUCCESS:
        failures.append(
            f"capture_failed:{status.value}:{getattr(capture, 'error_detail', None)}"
        )

    html_sha = getattr(capture, "html_sha256", None)
    if not _is_sha(html_sha):
        failures.append("invalid_html_sha256")
    elif isinstance(capture, RawCapture):
        actual_html_sha = hashlib.sha256(capture.html_bytes).hexdigest()
        if actual_html_sha != str(html_sha).lower():
            failures.append("html_sha256_mismatch")
    else:
        html_path = getattr(capture, "html_path", None)
        html_verified, _ = _verify_path_sha256(html_path, str(html_sha))
        if not html_verified:
            failures.append("html_artifact_missing_or_mismatched")

    screenshot_sha = getattr(capture, "screenshot_sha256", None)
    screenshot_path = getattr(capture, "screenshot_path", None)
    if not _is_sha(screenshot_sha):
        failures.append("invalid_screenshot_sha256")
    else:
        screenshot_verified, _ = _verify_path_sha256(
            screenshot_path,
            str(screenshot_sha),
        )
        if not screenshot_verified:
            failures.append("screenshot_artifact_missing_or_mismatched")

    if failures:
        return False, [f"clean_evidence_gate_failed:{failure}" for failure in failures]
    return True, ["clean_evidence_gate_passed"]


def _verify_path_sha256(
    path: object,
    expected_sha256: str,
) -> tuple[bool, str | None]:
    if path is None:
        return False, None
    evidence_path = Path(path)
    if not evidence_path.exists() or not evidence_path.is_file():
        return False, None
    actual = _sha256_path(evidence_path)
    return actual == expected_sha256.lower(), actual


def _sha256_path(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _select_source_hash(
    dom_hashes: DOMSubtreeHashes,
    content_hash: str | None,
    html_sha256: str | None,
    html_text: str,
) -> tuple[str, str]:
    # 优先选择最小的证据子树 hash；只有没有结构化 hash 时才退回 HTML/content hash。
    if dom_hashes.offer_block:
        return dom_hashes.offer_block, "dom_offer_block_sha256"
    if dom_hashes.price_block:
        return dom_hashes.price_block, "dom_price_block_sha256"
    if dom_hashes.composite:
        return dom_hashes.composite, "dom_composite_sha256"
    if _is_sha(content_hash):
        return str(content_hash), "content_hash_sha256"
    if _is_sha(html_sha256):
        return str(html_sha256).lower(), "html_sha256"
    return hashlib.sha256(html_text.encode("utf-8")).hexdigest(), "extraction_html_sha256"


def _extract_price(
    texts: dict[str, str | None],
    html_text: str,
) -> tuple[str | None, str | None, float | None]:
    # Booking 页面里有很多“像价格”的数字：床数、早餐价、每晚价、总价。
    # 这里不是拿第一个命中的数字，而是给候选价格打分后选最可信的。
    candidates = [
        (texts.get("price_block"), 300),
        (texts.get("taxes_fees_block"), 150),
        (_html_to_text(html_text), 0),
    ]
    scored_matches: list[tuple[int, int, str, str, float]] = []
    for candidate, source_priority in candidates:
        text = _clean_text(candidate)
        if not text:
            continue
        for match in _PRICE_RE.finditer(text):
            currency = match.group("currency") or match.group("currency_alt")
            amount_raw = match.group("amount") or match.group("amount_alt")
            amount = _parse_amount(amount_raw)
            if amount is None:
                continue
            raw_text = _clean_text(match.group(0))
            if raw_text is None:
                continue
            score = source_priority + _price_match_score(text, match, amount)
            scored_matches.append((score, match.start(), raw_text, currency, amount))

    if scored_matches:
        _, _, raw_text, currency, amount = max(
            scored_matches,
            key=lambda item: (item[0], -item[1], item[4]),
        )
        return raw_text, currency, amount
    return None, None, None


def _price_match_score(text: str, match: re.Match[str], amount: float) -> int:
    """Score explicit price candidates without returning unsupported values."""

    score = 0
    if match.group("currency"):
        score += 40
    if amount >= 10:
        score += 20
    else:
        score -= 80

    before = text[max(0, match.start() - 60) : match.start()].lower()
    after = text[match.end() : min(len(text), match.end() + 80)].lower()
    context = f"{before} {after}"

    if "price" in before[-25:]:
        score += 120
    if "total" in before[-40:]:
        score += 70
    if "per night" in after[:40]:
        score -= 30
    if "breakfast" in before[-40:] or "breakfast" in after[:40]:
        score -= 70
    if any(marker in context for marker in ("bed", "beds", "persons", "guests")):
        score -= 40

    return score


def _extract_taxes_included(
    texts: dict[str, str | None],
    html_text: str,
) -> bool | None:
    text = " ".join(
        filter(
            None,
            [
                texts.get("taxes_fees_block"),
                texts.get("price_block"),
                _html_to_text(html_text),
            ],
        )
    ).lower()
    if not text:
        return None
    false_markers = (
        "taxes not included",
        "taxes and fees not included",
        "excludes taxes",
        "excluded taxes",
        "not include taxes",
    )
    true_markers = (
        "includes taxes",
        "including taxes",
        "taxes included",
        "includes taxes and fees",
        "taxes and fees included",
        "incl. taxes",
    )
    if any(marker in text for marker in false_markers):
        return False
    if any(marker in text for marker in true_markers):
        return True
    return None


def _extract_taxes_fees_texts(
    texts: dict[str, str | None],
    html_text: str,
) -> list[str]:
    markers = (
        "charge",
        "charges",
        "city tax",
        "excluded",
        "included",
        "includes",
        "resort fee",
        "tax",
        "taxes",
        "vat",
    )
    sources = _text_sources(texts, ("taxes_fees_block", "price_block"), html_text)
    return _extract_marker_snippets(sources, markers, max_items=12, max_len=500)


def _extract_tax_fee_adjustment(
    texts: dict[str, str | None],
    html_text: str,
    taxes_fees_texts: list[str],
    raw_currency: str | None,
    raw_price: float | None,
    taxes_included: bool | None,
) -> dict[str, float | str | None]:
    if raw_price is None:
        return _tax_fee_adjustment_payload(None, None, None)

    if taxes_included is True:
        return _tax_fee_adjustment_payload(
            0.0,
            raw_price,
            "display_price_declares_taxes_fees_included",
            raw_currency=raw_currency,
        )

    tax_fee_text = " ".join(taxes_fees_texts)
    visible_text = " ".join(
        filter(
            None,
            [
                texts.get("taxes_fees_block"),
                texts.get("price_block"),
                tax_fee_text,
                _html_to_text(html_text),
            ],
        )
    )
    excluded_text = _excluded_tax_fee_segment(tax_fee_text)
    if not excluded_text:
        excluded_text = _excluded_tax_fee_segment(visible_text)
    if not excluded_text:
        return _tax_fee_adjustment_payload(
            None,
            None,
            "no_visible_excluded_mandatory_tax_fee_segment",
            raw_currency=raw_currency,
        )

    nights = _extract_nights(visible_text)
    fixed_total, fixed_notes = _excluded_fixed_fee_total(excluded_text, nights)
    percent_total, percent_notes = _excluded_percent_tax_total(excluded_text, raw_price)
    excluded_total = fixed_total + percent_total
    if excluded_total <= 0:
        return _tax_fee_adjustment_payload(
            None,
            None,
            "excluded_tax_fee_segment_present_but_no_amount_parsed",
            raw_currency=raw_currency,
        )

    note_parts = [
        "visible_excluded_mandatory_tax_fee_adjustment",
        f"nights={nights}" if nights is not None else "nights_unknown",
        *fixed_notes,
        *percent_notes,
    ]
    gross_raw = raw_price + excluded_total
    return _tax_fee_adjustment_payload(
        excluded_total,
        gross_raw,
        "|".join(note_parts),
        raw_currency=raw_currency,
    )


def _extract_included_tax_fee_adjustment(
    texts: dict[str, str | None],
    html_text: str,
    taxes_fees_texts: list[str],
    raw_currency: str | None,
    raw_price: float | None,
) -> dict[str, float | str | None]:
    if raw_price is None:
        return _included_tax_fee_adjustment_payload(None, None, raw_currency)

    tax_fee_text = " ".join(taxes_fees_texts)
    visible_text = " ".join(
        filter(
            None,
            [
                texts.get("taxes_fees_block"),
                texts.get("price_block"),
                tax_fee_text,
                _html_to_text(html_text),
            ],
        )
    )
    included_text = _included_tax_fee_segment(tax_fee_text)
    if not included_text:
        included_text = _included_tax_fee_segment(visible_text)
    if not included_text:
        return _included_tax_fee_adjustment_payload(
            None,
            "no_visible_included_mandatory_tax_fee_segment",
            raw_currency,
        )

    nights = _extract_nights(visible_text)
    fixed_total, fixed_notes = _included_fixed_fee_total(included_text, nights)
    percent_total, percent_notes = _included_percent_tax_total(
        included_text,
        raw_price,
    )
    included_total = fixed_total + percent_total
    if included_total <= 0:
        return _included_tax_fee_adjustment_payload(
            None,
            "included_tax_fee_segment_present_but_no_amount_parsed",
            raw_currency,
        )

    note_parts = [
        "visible_included_mandatory_tax_fee_adjustment",
        f"nights={nights}" if nights is not None else "nights_unknown",
        *fixed_notes,
        *percent_notes,
    ]
    return _included_tax_fee_adjustment_payload(
        included_total,
        "|".join(note_parts),
        raw_currency,
    )


def _extract_base_price_estimate(
    texts: dict[str, str | None],
    html_text: str,
    taxes_fees_texts: list[str],
    raw_currency: str | None,
    raw_price: float | None,
    taxes_included: bool | None,
    included_mandatory_fees_raw: float | None,
    included_tax_fee_adjustment_note: str | None,
) -> dict[str, float | str | None]:
    if raw_price is None:
        return _base_price_adjustment_payload(
            None,
            "base_rate_unavailable_no_display_price",
            raw_currency,
        )

    if included_mandatory_fees_raw is not None and included_mandatory_fees_raw > 0:
        base_raw = max(raw_price - included_mandatory_fees_raw, 0.0)
        note = "visible_included_mandatory_tax_fee_stripped"
        if included_tax_fee_adjustment_note:
            note = f"{note}|{included_tax_fee_adjustment_note}"
        return _base_price_adjustment_payload(base_raw, note, raw_currency)

    tax_fee_text = " ".join(taxes_fees_texts)
    visible_text = " ".join(
        filter(
            None,
            [
                texts.get("taxes_fees_block"),
                texts.get("price_block"),
                tax_fee_text,
                _html_to_text(html_text),
            ],
        )
    )
    if taxes_included is True:
        return _base_price_adjustment_payload(
            None,
            "display_price_declares_taxes_fees_included_without_visible_strippable_amount",
            raw_currency,
        )

    if taxes_included is False or _excluded_tax_fee_segment(visible_text):
        return _base_price_adjustment_payload(
            raw_price,
            "display_price_used_as_base_rate_no_visible_included_mandatory_tax_fee",
            raw_currency,
        )

    return _base_price_adjustment_payload(
        None,
        "base_rate_unavailable_no_explicit_tax_fee_basis",
        raw_currency,
    )


def _tax_fee_adjustment_payload(
    excluded_raw: float | None,
    gross_raw: float | None,
    note: str | None,
    *,
    raw_currency: str | None = None,
) -> dict[str, float | str | None]:
    excluded_usd = normalize_price_to_usd(raw_currency, excluded_raw)
    gross_usd = normalize_price_to_usd(raw_currency, gross_raw)
    return {
        "excluded_mandatory_fees_raw": (
            round(excluded_raw, 2) if excluded_raw is not None else None
        ),
        "excluded_mandatory_fees_usd": (
            round(excluded_usd, 2) if excluded_usd is not None else None
        ),
        "gross_price_raw_estimate": (
            round(gross_raw, 2) if gross_raw is not None else None
        ),
        "gross_price_usd_estimate": (
            round(gross_usd, 2) if gross_usd is not None else None
        ),
        "tax_fee_adjustment_note": note,
    }


def _included_tax_fee_adjustment_payload(
    included_raw: float | None,
    note: str | None,
    raw_currency: str | None,
) -> dict[str, float | str | None]:
    included_usd = normalize_price_to_usd(raw_currency, included_raw)
    return {
        "included_mandatory_fees_raw": (
            round(included_raw, 2) if included_raw is not None else None
        ),
        "included_mandatory_fees_usd": (
            round(included_usd, 2) if included_usd is not None else None
        ),
        "included_tax_fee_adjustment_note": note,
    }


def _base_price_adjustment_payload(
    base_raw: float | None,
    note: str | None,
    raw_currency: str | None,
) -> dict[str, float | str | None]:
    base_usd = normalize_price_to_usd(raw_currency, base_raw)
    return {
        "base_price_raw_estimate": (
            round(base_raw, 2) if base_raw is not None else None
        ),
        "base_price_usd_estimate": (
            round(base_usd, 2) if base_usd is not None else None
        ),
        "base_price_adjustment_note": note,
    }


def _excluded_tax_fee_segment(text: str) -> str | None:
    if not text:
        return None
    match = re.search(
        r"\bExcluded:\s*(?P<segment>.*?)(?:\bVery good breakfast\b|\bBreakfast\b|"
        r"\bFree cancellation\b|\bPay nothing\b|\bSelect rooms\b|$)",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    return _clean_text(match.group("segment"))


def _included_tax_fee_segment(text: str) -> str | None:
    if not text:
        return None
    match = re.search(
        r"\bIncluded:\s*(?P<segment>.*?)(?:\bExcluded:|"
        r"\bVery good breakfast\b|\bBreakfast\b|\bFree cancellation\b|"
        r"\bPay nothing\b|\bSelect rooms\b|$)",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    return _clean_text(match.group("segment"))


def _extract_nights(text: str) -> int | None:
    match = re.search(r"\b(?P<nights>\d{1,2})\s+nights?\b", text, re.IGNORECASE)
    if not match:
        return None
    try:
        nights = int(match.group("nights"))
    except ValueError:
        return None
    return nights if nights > 0 else None


def _excluded_fixed_fee_total(
    text: str,
    nights: int | None,
) -> tuple[float, list[str]]:
    total = 0.0
    notes: list[str] = []
    for match in _PRICE_RE.finditer(text):
        amount_raw = match.group("amount") or match.group("amount_alt")
        amount = _parse_amount(amount_raw)
        if amount is None:
            continue
        after = text[match.end() : min(len(text), match.end() + 80)].lower()
        multiplier = nights if nights is not None and "per night" in after else 1
        total += amount * multiplier
        notes.append(
            f"fixed_fee={amount:g}x{multiplier}"
            if multiplier != 1
            else f"fixed_fee={amount:g}"
        )
    return total, notes


def _included_fixed_fee_total(
    text: str,
    nights: int | None,
) -> tuple[float, list[str]]:
    total = 0.0
    notes: list[str] = []
    for match in _PRICE_RE.finditer(text):
        amount_raw = match.group("amount") or match.group("amount_alt")
        amount = _parse_amount(amount_raw)
        if amount is None:
            continue
        after = text[match.end() : min(len(text), match.end() + 80)].lower()
        multiplier = nights if nights is not None and "per night" in after else 1
        total += amount * multiplier
        notes.append(
            f"included_fixed_fee={amount:g}x{multiplier}"
            if multiplier != 1
            else f"included_fixed_fee={amount:g}"
        )
    return total, notes


def _excluded_percent_tax_total(text: str, raw_price: float) -> tuple[float, list[str]]:
    total = 0.0
    notes: list[str] = []
    for match in re.finditer(
        r"(?P<percent>\d+(?:\.\d+)?)\s*%\s*(?:tax|taxes|vat)",
        text,
        flags=re.IGNORECASE,
    ):
        percent = _parse_amount(match.group("percent"))
        if percent is None:
            continue
        value = raw_price * (percent / 100.0)
        total += value
        notes.append(f"percent_tax={percent:g}%_applied_to_display_price")
    return total, notes


def _included_percent_tax_total(text: str, raw_price: float) -> tuple[float, list[str]]:
    total = 0.0
    notes: list[str] = []
    for match in re.finditer(
        r"(?P<percent>\d+(?:\.\d+)?)\s*%\s*(?:tax|taxes|vat)",
        text,
        flags=re.IGNORECASE,
    ):
        percent = _parse_amount(match.group("percent"))
        if percent is None:
            continue
        value = raw_price * (percent / (100.0 + percent))
        total += value
        notes.append(f"included_percent_tax={percent:g}%_stripped_from_display_price")
    return total, notes


def _extract_breakfast_included(
    texts: dict[str, str | None],
    html_text: str,
) -> bool | None:
    text = " ".join(
        filter(
            None,
            [
                texts.get("conditions_block"),
                texts.get("taxes_fees_block"),
                texts.get("price_block"),
                _html_to_text(html_text),
            ],
        )
    ).lower()
    if not text or "breakfast" not in text:
        return None
    excluded_markers = (
        "breakfast not included",
        "does not include breakfast",
        "excluding breakfast",
        "breakfast excluded",
        "breakfast available",
        "breakfast for",
        "breakfast s$",
        "breakfast us$",
        "breakfast $",
    )
    included_markers = (
        "breakfast included",
        "includes breakfast",
        "including breakfast",
        "with breakfast",
    )
    if any(marker in text for marker in excluded_markers):
        return False
    if any(marker in text for marker in included_markers):
        return True
    return None


def _extract_price_basis(
    texts: dict[str, str | None],
    html_text: str,
    price_raw: str | None,
) -> str | None:
    text = " ".join(
        filter(
            None,
            [
                texts.get("price_block"),
                texts.get("taxes_fees_block"),
                _html_to_text(html_text),
            ],
        )
    ).lower()
    if not text:
        return None
    price = (price_raw or "").lower()
    if price and price in text:
        index = text.find(price)
        context = text[max(0, index - 120) : index + len(price) + 160]
    else:
        context = text
    per_night_markers = ("per night", "/ night", "nightly")
    total_markers = (
        "total",
        "price",
        "2 nights",
        "3 nights",
        "4 nights",
        "for your stay",
        "final price",
    )
    if any(marker in context for marker in per_night_markers):
        if any(marker in context for marker in total_markers):
            return "total_stay_with_per_night_context"
        return "per_night"
    if any(marker in context for marker in total_markers):
        return "total_stay"
    return None


def _extract_cancellation_policy(
    texts: dict[str, str | None],
    html_text: str,
) -> str | None:
    for text in _extract_condition_texts(texts, html_text):
        lowered = text.lower()
        if "cancellation" in lowered or "cancel" in lowered or "refund" in lowered:
            return text[:500]
    return None


def _extract_condition_texts(
    texts: dict[str, str | None],
    html_text: str,
) -> list[str]:
    sources = _text_sources(
        texts,
        ("conditions_block", "taxes_fees_block", "price_block"),
        html_text,
    )
    snippets = _extract_marker_snippets(
        sources,
        _CONDITION_MARKERS,
        max_items=12,
        max_len=500,
    )
    if snippets:
        return snippets
    return _extract_marker_snippets(
        [_html_to_text(html_text)],
        _CONDITION_MARKERS,
        max_items=12,
        max_len=500,
    )


def _extract_promotion_label(
    texts: dict[str, str | None],
    html_text: str,
) -> str | None:
    promotion_texts = _extract_promotion_texts(texts, html_text)
    return promotion_texts[0] if promotion_texts else None


def _extract_promotion_texts(
    texts: dict[str, str | None],
    html_text: str,
) -> list[str]:
    sources = _text_sources(
        texts,
        ("promotion_block", "price_block", "taxes_fees_block", "conditions_block"),
        html_text,
    )
    snippets = _extract_marker_snippets(
        sources,
        _PROMOTION_MARKERS,
        max_items=12,
        max_len=300,
    )
    if snippets:
        return snippets
    return _extract_marker_snippets(
        [_html_to_text(html_text)],
        _PROMOTION_MARKERS,
        max_items=12,
        max_len=300,
    )


def _text_sources(
    texts: dict[str, str | None],
    keys: tuple[str, ...],
    html_text: str,
) -> list[str]:
    sources = [_clean_text(texts.get(key)) for key in keys]
    targeted = [source for source in sources if source]
    return targeted or [_html_to_text(html_text)]


def _extract_marker_snippets(
    sources: list[str],
    markers: tuple[str, ...],
    *,
    max_items: int,
    max_len: int,
) -> list[str]:
    snippets: list[str] = []
    seen: set[str] = set()
    for source in sources:
        for part in _iter_text_parts(source):
            cleaned = _clean_text(part)
            if not cleaned:
                continue
            lowered = cleaned.lower()
            if not any(marker in lowered for marker in markers):
                continue
            snippet = cleaned[:max_len]
            key = snippet.casefold()
            if key in seen:
                continue
            snippets.append(snippet)
            seen.add(key)
            if len(snippets) >= max_items:
                return snippets
    return snippets


def _iter_text_parts(text: str) -> list[str]:
    parts: list[str] = []
    for part in _SENTENCE_SPLIT_RE.split(text):
        cleaned = _clean_text(part)
        if not cleaned:
            continue
        parts.extend(_split_long_part(cleaned))
    return parts


def _split_long_part(text: str, *, max_len: int = 800) -> list[str]:
    if len(text) <= max_len:
        return [text]
    words = text.split()
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        next_len = current_len + len(word) + (1 if current else 0)
        if current and next_len > max_len:
            chunks.append(" ".join(current))
            current = [word]
            current_len = len(word)
            continue
        current.append(word)
        current_len = next_len
    if current:
        chunks.append(" ".join(current))
    return chunks


def _html_to_text(html: str) -> str:
    try:
        from bs4 import BeautifulSoup  # type: ignore[import]

        return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    except ImportError:
        pass

    try:
        from selectolax.parser import HTMLParser  # type: ignore[import]

        return " ".join(HTMLParser(html).text().split())
    except ImportError:
        pass

    return _clean_text(re.sub(r"<[^>]+>", " ", html)) or ""


def _parse_amount(raw: str | None) -> float | None:
    if not raw:
        return None
    normalized = raw.replace(",", "").replace(" ", "")
    try:
        return float(normalized)
    except ValueError:
        return None


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def _is_sha(value: object) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value))


def _sha_or_none(value: object) -> str | None:
    return str(value).lower() if _is_sha(value) else None
