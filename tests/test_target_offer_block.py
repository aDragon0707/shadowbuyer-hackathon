"""Target-room offer block extraction tests.

These tests guard the Grand Luxe same-offer transition: once a target room is
configured, extraction must be scoped to that offer block and must not fall
back to the first page-level price.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest

from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.models.capture import CaptureStatus, RawCapture
from shadowbuyer.models.report import DisparityLabel
from shadowbuyer.storage.evidence import sha256_bytes


def _capture(tmp_path: Path, html: str) -> RawCapture:
    screenshot = tmp_path / "screen.png"
    screenshot.write_bytes(b"screen")
    html_bytes = html.encode("utf-8")
    return RawCapture(
        capture_id="cap-grand-luxe",
        task_id="task-grand-luxe",
        experiment_id="exp-grand-luxe",
        country="SG",
        sample_index=0,
        target_url="https://www.booking.com/hotel/example.html",
        html_bytes=html_bytes,
        html_sha256=sha256_bytes(html_bytes),
        screenshot_path=screenshot,
        screenshot_sha256=sha256_bytes(b"screen"),
        headers_sent={"User-Agent": "TargetOfferTest/1.0"},
        trace_id="trace-grand-luxe",
        fetched_at=datetime.now(timezone.utc),
        response_time_ms=10,
        status=CaptureStatus.SUCCESS,
        http_status_code=200,
    )


def test_target_room_extraction_uses_grand_luxe_block(tmp_path: Path) -> None:
    asyncio.run(_target_room_extraction_uses_grand_luxe_block(tmp_path))


async def _target_room_extraction_uses_grand_luxe_block(tmp_path: Path) -> None:
    html = """
    <html><body>
      <table id="availability">
        <tr data-block-id="deluxe-1">
          <td><span data-testid="roomtype-name">Deluxe Room</span></td>
          <td><div data-testid="price-and-discounts">S$ 188</div></td>
          <td><div data-testid="conditions">Non-refundable</div></td>
        </tr>
        <tr data-block-id="grand-luxe-1">
          <td><span data-testid="roomtype-name">Grand Luxe Room</span></td>
          <td>
            <div data-testid="price-and-discounts">S$ 776</div>
            <div data-testid="taxes-and-charges">Includes taxes and fees</div>
          </td>
          <td>
            <div data-testid="conditions">
              Free cancellation before 24 hours. Breakfast included.
            </div>
            <div data-testid="promotion">Genius deal</div>
          </td>
        </tr>
      </table>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Room",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.offer_block_match_status == "matched"
    assert result.source_hash_kind == "dom_offer_block_sha256"
    assert result.offer_block_sha256 == result.dom_subtree_hashes.offer_block
    assert result.room_title == "Grand Luxe Room"
    assert result.currency == "S$"
    assert result.raw_price == pytest.approx(776.0)
    assert result.price_raw_text == "S$ 776"
    assert result.taxes_included is True
    assert "Free cancellation" in (result.cancellation_policy or "")
    assert result.promotion_label == "Genius deal"
    assert "S$ 188" not in (result.offer_block_text or "")


def test_target_room_missing_does_not_fallback_to_first_price(tmp_path: Path) -> None:
    asyncio.run(_target_room_missing_does_not_fallback_to_first_price(tmp_path))


async def _target_room_missing_does_not_fallback_to_first_price(tmp_path: Path) -> None:
    html = """
    <html><body>
      <div data-testid="property-card">
        <div data-testid="title">Some Other Hotel</div>
        <span data-testid="price-and-discounted-price">US$ 111</span>
      </div>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Room",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.offer_block_match_status == "target_room_not_found"
    assert result.price_value is None
    assert result.raw_price is None
    assert result.normalized_usd_price is None
    assert result.price_raw_text is None
    assert "price_not_found" in (result.extraction_note or "")


def test_target_room_price_selection_ignores_bed_count(tmp_path: Path) -> None:
    asyncio.run(_target_room_price_selection_ignores_bed_count(tmp_path))


async def _target_room_price_selection_ignores_bed_count(tmp_path: Path) -> None:
    html = """
    <html><body>
      <tr data-block-id="grand-luxe-1">
        <td>
          <span data-testid="roomtype-name">
            Grand Luxe Family Queen Room with Sofa Bed
          </span>
          1 sofa bed and 2 large double beds Room 68 m2
        </td>
        <td>
          Max persons: 2 S$ 7,664
          Price S$ 7,664
          Includes taxes and charges
          Very good breakfast S$ 77
          Free cancellation before 13 June 2026
        </td>
      </tr>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.offer_block_match_status == "matched"
    assert result.price_raw_text == "S$ 7,664"
    assert result.raw_price == pytest.approx(7664.0)


def test_target_room_price_selection_prefers_total_over_per_night(
    tmp_path: Path,
) -> None:
    asyncio.run(_target_room_price_selection_prefers_total_over_per_night(tmp_path))


async def _target_room_price_selection_prefers_total_over_per_night(
    tmp_path: Path,
) -> None:
    html = """
    <html><body>
      <tr data-block-id="grand-luxe-1">
        <td>
          <span data-testid="roomtype-name">
            Grand Luxe Family Queen Room with Sofa Bed
          </span>
          1 sofa bed and 2 large double beds Room 730 feet2
        </td>
        <td>
          Max persons: 2 US$2,545 per night US$5,220
          Price US$5,220
          2 nights Included: US$ 65 Resort fee per night
          Free cancellation before 13 June 2026
        </td>
      </tr>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.offer_block_match_status == "matched"
    assert result.price_raw_text == "US$5,220"
    assert result.raw_price == pytest.approx(5220.0)


def test_target_room_extracts_condition_equivalence_fields(tmp_path: Path) -> None:
    asyncio.run(_target_room_extracts_condition_equivalence_fields(tmp_path))


async def _target_room_extracts_condition_equivalence_fields(tmp_path: Path) -> None:
    html = """
    <html><body>
      <tr data-block-id="grand-luxe-1">
        <td>
          <span data-testid="roomtype-name">
            Grand Luxe Family Queen Room with Sofa Bed
          </span>
        </td>
        <td>
          <div data-testid="price-and-discounts">Price S$ 7,664</div>
          <div data-testid="price-for-x-nights">2 nights Includes taxes and charges</div>
          <div data-testid="conditions">
            Free cancellation before 13 June 2026. Breakfast included.
          </div>
        </td>
      </tr>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.price_basis == "total_stay"
    assert result.breakfast_included is True
    assert result.taxes_included is True
    assert result.taxes_fees_texts


def test_condition_equivalence_gate_blocks_tax_fee_mismatch(tmp_path: Path) -> None:
    asyncio.run(_condition_equivalence_gate_blocks_tax_fee_mismatch(tmp_path))


async def _condition_equivalence_gate_blocks_tax_fee_mismatch(tmp_path: Path) -> None:
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )
    sg_html = """
    <html><body><tr>
      <td><span data-testid="roomtype-name">Grand Luxe Family Queen Room with Sofa Bed</span></td>
      <td>
        <div data-testid="price-and-discounts">Price S$ 7,664</div>
        <div data-testid="price-for-x-nights">2 nights Includes taxes and charges</div>
        <div data-testid="conditions">Free cancellation before 13 June 2026. Breakfast included.</div>
      </td>
    </tr></body></html>
    """
    us_html = """
    <html><body><tr>
      <td><span data-testid="roomtype-name">Grand Luxe Family Queen Room with Sofa Bed</span></td>
      <td>
        <div data-testid="price-and-discounts">Price US$5,220</div>
        <div data-testid="price-for-x-nights">2 nights Excludes city tax and resort fee</div>
        <div data-testid="conditions">Free cancellation before 13 June 2026. Breakfast included.</div>
      </td>
    </tr></body></html>
    """
    sg = await reviewer.extract(_capture(tmp_path, sg_html))
    us_capture = _capture(tmp_path, us_html)
    us_capture.country = "US"
    us = await reviewer.extract(us_capture)

    report = await AuditReviewer("audit", min_samples_per_country=1).run(
        [sg, us],
        "exp-grand-luxe",
        ["SG", "US"],
    )

    assert report.condition_equivalence is not None
    assert report.condition_equivalence.evaluated is True
    assert report.condition_equivalence.equivalent is False
    assert "taxes_fees_included_excluded" in report.condition_equivalence.blocking_fields
    assert DisparityLabel.FEE_TRANSPARENCY_ASYMMETRY in report.labels
    assert DisparityLabel.CONDITIONS_DISPARITY in report.labels


def test_tax_fee_adjustment_layer_preserves_display_and_estimates_gross(
    tmp_path: Path,
) -> None:
    asyncio.run(_tax_fee_adjustment_layer_preserves_display_and_estimates_gross(tmp_path))


async def _tax_fee_adjustment_layer_preserves_display_and_estimates_gross(
    tmp_path: Path,
) -> None:
    html = """
    <html><body>
      <tr data-block-id="grand-luxe-1">
        <td>
          <span data-testid="roomtype-name">
            Grand Luxe Family Queen Room with Sofa Bed
          </span>
        </td>
        <td>
          Max persons: 2 US$2,545 per night US$5,220
          Price US$5,220
          2 nights Included: US$ 65 Resort fee per night
          Excluded: US$ 5.5 City tax per night, 14.75 % Tax
          Very good breakfast US$60
          Free cancellation before 13 June 2026
        </td>
      </tr>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.raw_price == pytest.approx(5220.0)
    assert result.normalized_usd_price == pytest.approx(5220.0)
    assert result.excluded_mandatory_fees_raw == pytest.approx(780.95)
    assert result.excluded_mandatory_fees_usd == pytest.approx(780.95)
    assert result.gross_price_raw_estimate == pytest.approx(6000.95)
    assert result.gross_price_usd_estimate == pytest.approx(6000.95)
    assert result.included_mandatory_fees_raw == pytest.approx(130.0)
    assert result.included_mandatory_fees_usd == pytest.approx(130.0)
    assert result.base_price_raw_estimate == pytest.approx(5090.0)
    assert result.base_price_usd_estimate == pytest.approx(5090.0)
    assert "included_fixed_fee=65x2" in (
        result.base_price_adjustment_note or ""
    )
    assert "percent_tax=14.75%_applied_to_display_price" in (
        result.tax_fee_adjustment_note or ""
    )
    assert "tax_fee_adjustment:" in (result.extraction_note or "")


def test_tax_fee_adjustment_layer_marks_included_display_as_gross(
    tmp_path: Path,
) -> None:
    asyncio.run(_tax_fee_adjustment_layer_marks_included_display_as_gross(tmp_path))


async def _tax_fee_adjustment_layer_marks_included_display_as_gross(
    tmp_path: Path,
) -> None:
    html = """
    <html><body>
      <tr data-block-id="grand-luxe-1">
        <td>
          <span data-testid="roomtype-name">
            Grand Luxe Family Queen Room with Sofa Bed
          </span>
        </td>
        <td>
          Price S$ 7,664
          Includes taxes and charges
          Very good breakfast S$ 77
          Free cancellation before 13 June 2026
        </td>
      </tr>
    </body></html>
    """
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )

    result = await reviewer.extract(_capture(tmp_path, html))

    assert result.taxes_included is True
    assert result.excluded_mandatory_fees_raw == pytest.approx(0.0)
    assert result.gross_price_raw_estimate == pytest.approx(7664.0)
    assert result.gross_price_usd_estimate == pytest.approx(5671.36)
    assert result.base_price_raw_estimate is None
    assert result.base_price_usd_estimate is None
    assert result.base_price_adjustment_note == (
        "display_price_declares_taxes_fees_included_without_visible_strippable_amount"
    )


def test_audit_report_carries_displayed_and_gross_arrays(tmp_path: Path) -> None:
    asyncio.run(_audit_report_carries_displayed_and_gross_arrays(tmp_path))


async def _audit_report_carries_displayed_and_gross_arrays(tmp_path: Path) -> None:
    reviewer = ExtractionReviewer(
        "extract-target",
        target_room_title="Grand Luxe Family Queen Room with Sofa Bed",
    )
    sg_html = """
    <html><body><tr>
      <td><span data-testid="roomtype-name">Grand Luxe Family Queen Room with Sofa Bed</span></td>
      <td>Price S$ 7,664 Includes taxes and charges Free cancellation before 13 June 2026</td>
    </tr></body></html>
    """
    us_html = """
    <html><body><tr>
      <td><span data-testid="roomtype-name">Grand Luxe Family Queen Room with Sofa Bed</span></td>
      <td>
        Price US$5,220 2 nights
        Excluded: US$ 5.5 City tax per night, 14.75 % Tax
        Free cancellation before 13 June 2026
      </td>
    </tr></body></html>
    """
    sg = await reviewer.extract(_capture(tmp_path, sg_html))
    us_capture = _capture(tmp_path, us_html)
    us_capture.country = "US"
    us = await reviewer.extract(us_capture)

    report = await AuditReviewer("audit", min_samples_per_country=1).run(
        [sg, us],
        "exp-grand-luxe",
        ["SG", "US"],
    )
    by_country = {aggregate.country: aggregate for aggregate in report.aggregates}

    assert by_country["SG"].price_amounts == pytest.approx([5671.36])
    assert by_country["SG"].gross_price_amounts == pytest.approx([5671.36])
    assert by_country["SG"].base_price_amounts == []
    assert by_country["US"].price_amounts == pytest.approx([5220.0])
    assert by_country["US"].gross_price_amounts == pytest.approx([6000.95])
    assert by_country["US"].base_price_amounts == pytest.approx([5220.0])
    assert any(
        "base_price_usd_estimate" in note for note in report.methodology_notes
    )
