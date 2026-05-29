"""Offline demo replay tests."""

from __future__ import annotations

from pathlib import Path

from shadowbuyer.demo_replay import DEFAULT_MANIFEST, DEFAULT_REPORT, format_summary, replay_summary


def test_demo_replay_summarizes_example_artifacts() -> None:
    root = Path(__file__).resolve().parents[1]
    summary = replay_summary(root / DEFAULT_MANIFEST, root / DEFAULT_REPORT)

    assert summary["experiment_id"] == "grand-luxe-same-offer-x10-20260427T101610Z"
    assert summary["captures"]["total"] == 20
    assert summary["captures"]["clean"] == 20
    assert summary["captures"]["failed_or_unverified"] == 0
    assert summary["captures"]["target_block_crops"] == 20
    assert summary["observations"]["target_offer_statuses"] == {"matched": 20}
    assert summary["report"]["primary_p_value"] == 1.593791168806624e-05
    assert summary["booking_signal_lenses"]["tax_fee_statuses"]["SG"] == {"included": 10}
    assert summary["booking_signal_lenses"]["tax_fee_statuses"]["US"] == {
        "excluded_or_not_included": 10
    }
    assert summary["booking_signal_lenses"]["cancellation_policy"]["SG"] == {
        "Free cancellation before 13 June 2026": 10
    }
    assert summary["booking_signal_lenses"]["breakfast_included"]["US"] == {
        "False": 10
    }
    assert "legal discrimination" in summary["claim_boundary"]


def test_demo_replay_text_includes_judge_facing_sections() -> None:
    root = Path(__file__).resolve().parents[1]
    text = format_summary(replay_summary(root / DEFAULT_MANIFEST, root / DEFAULT_REPORT))

    assert "ShadowBuyer Offline Replay" in text
    assert "Displayed Price Lens" in text
    assert "Gross Estimate Lens" in text
    assert "Booking Signal Lenses" in text
    assert "tax_fee_statuses" in text
    assert "cancellation_policy" in text
    assert "Condition Gate" in text
