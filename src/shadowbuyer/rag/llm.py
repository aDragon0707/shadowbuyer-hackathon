"""LLM extraction call — strict JSON-only, null > guess.

中转说明：
  base_url = "https://lanyiapi.com"
  使用标准 Anthropic SDK，传入 base_url 即可透明切换到中转节点。
  支持 /v1/messages（SDK 默认路径）。
  图像输入通过 base64 编码传入 SDK，需要 Python base64 库辅助。
"""

from __future__ import annotations

import base64
import json
import logging
from pathlib import Path

from shadowbuyer.models.capture import RawCapture
from shadowbuyer.models.extraction import ConditionsEvidence, OfferObservation, PriceEvidence
from shadowbuyer.stats.fx import normalize_currency_code, normalize_price_to_usd

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a structured data extractor for hotel pricing research.
Extract ONLY what is explicitly visible in the provided content.
Return valid JSON matching the schema below.
If a field is not clearly present, set it to null — never guess or infer.
Do not fabricate currency, prices, or policy text.

Schema:
{
    "price": {
    "raw_text": string|null,
    "currency": string|null,
    "amount": number|null,
    "per_night": bool|null,
    "taxes_included": bool|null
  },
  "conditions": {
    "cancellation_policy": string|null,
    "prepayment_required": bool|null,
    "breakfast_included": bool|null,
    "promotion_label": string|null
  },
  "room_title": string|null
}
"""


def _make_client(api_key: str, base_url: str):
    """Return an AsyncAnthropic client pointed at base_url (中转 or 官方)."""
    import anthropic  # type: ignore[import]

    kwargs: dict = {"api_key": api_key}
    if base_url:
        kwargs["base_url"] = base_url
    return anthropic.AsyncAnthropic(**kwargs)


def _encode_screenshot(screenshot_path: Path) -> str | None:
    """Return base64-encoded PNG bytes, or None if the file is unavailable."""
    try:
        if screenshot_path.exists() and screenshot_path.stat().st_size > 0:
            return base64.standard_b64encode(screenshot_path.read_bytes()).decode("utf-8")
    except Exception as exc:
        logger.debug("Screenshot encode failed: %s", exc)
    return None


def _build_messages(html_snippet: str, screenshot_b64: str | None) -> list[dict]:
    """Build the messages list.

    Strategy:
    - Always include the cleaned HTML snippet as primary text evidence.
    - If a valid screenshot is available, prepend it as an image block so the
      model can cross-check rendered price against machine-readable source.
    """
    text_block = {
        "type": "text",
        "text": (
            "Below is the raw HTML snippet from the hotel page. "
            "Extract the JSON as instructed.\n\n"
            f"<html_snippet>\n{html_snippet[:6000]}\n</html_snippet>"
        ),
    }

    if screenshot_b64:
        content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": screenshot_b64,
                },
            },
            text_block,
        ]
    else:
        content = [text_block]

    return [{"role": "user", "content": content}]


async def extract_offer(
    capture: RawCapture,
    html_snippet: str,
    observation_id: str,
    *,
    model: str = "claude-sonnet-4-6",
    api_key: str = "",
    base_url: str = "https://lanyiapi.com",
    max_tokens: int = 512,
    use_screenshot: bool = True,
) -> OfferObservation:
    """Call LLM via 中转 to extract a structured OfferObservation.

    Falls back to empty observation (llm_used=False) if api_key is absent
    or the call fails — never raises, never guesses.
    """
    from datetime import datetime, timezone

    raw: dict = {}
    llm_used = False

    if api_key:
        screenshot_b64 = _encode_screenshot(capture.screenshot_path) if use_screenshot else None
        messages = _build_messages(html_snippet, screenshot_b64)

        try:
            client = _make_client(api_key, base_url)
            message = await client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=_SYSTEM_PROMPT,
                messages=messages,
            )
            text = message.content[0].text if message.content else "{}"
            # Strip markdown code fences if the model wraps the JSON
            text = text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            raw = json.loads(text.strip())
            llm_used = True
        except json.JSONDecodeError as exc:
            logger.warning(
                "LLM returned non-JSON for capture %s: %s", capture.capture_id, exc
            )
        except Exception as exc:
            logger.warning(
                "LLM extraction failed for capture %s: %s", capture.capture_id, exc
            )

    price_data = raw.get("price") or {}
    cond_data = raw.get("conditions") or {}
    price_evidence = PriceEvidence(
        **{k: price_data.get(k) for k in PriceEvidence.model_fields}
    )
    raw_currency = normalize_currency_code(
        price_evidence.raw_currency or price_evidence.currency
    )
    raw_price = price_evidence.raw_price
    if raw_price is None:
        raw_price = price_evidence.amount
    normalized_usd_price = price_evidence.normalized_usd_price
    if normalized_usd_price is None:
        normalized_usd_price = normalize_price_to_usd(raw_currency, raw_price)
    price_evidence = price_evidence.model_copy(
        update={
            "raw_currency": raw_currency,
            "raw_price": raw_price,
            "normalized_usd_price": normalized_usd_price,
        }
    )

    return OfferObservation(
        observation_id=observation_id,
        capture_id=capture.capture_id,
        experiment_id=capture.experiment_id,
        country=capture.country,
        sample_index=capture.sample_index,
        screenshot_path=capture.screenshot_path,
        screenshot_sha256=capture.screenshot_sha256,
        price=price_evidence,
        conditions=ConditionsEvidence(
            **{k: cond_data.get(k) for k in ConditionsEvidence.model_fields}
        ),
        room_title=raw.get("room_title"),
        dom_composite_hash=capture.dom_subtree_hashes.composite,
        llm_used=llm_used,
        llm_model=model if llm_used else None,
        extracted_at=datetime.now(timezone.utc),
    )
