"""Tests for data model contracts."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from shadowbuyer.models.capture import CaptureStatus, DOMSubtreeHashes, RawCapture
from shadowbuyer.models.experiment import ExperimentPlan, FingerprintProfile, JitterPolicy, ScreenshotPolicy
from shadowbuyer.models.extraction import OfferObservation, PriceEvidence
from shadowbuyer.models.metadata import StudyDesignMetadata
from shadowbuyer.models.report import CountryAggregate, DisparityLabel, DisparityReport
from shadowbuyer.models.request import CanonicalRequestContext, WorkerSampleTask


def _dummy_capture(
    capture_id: str = "c1",
    country: str = "CN",
    status: CaptureStatus = CaptureStatus.SUCCESS,
) -> RawCapture:
    html = b"<html><body>Test</body></html>"
    return RawCapture(
        capture_id=capture_id,
        task_id="t1",
        experiment_id="exp1",
        country=country,
        sample_index=0,
        target_url="https://example.com",
        html_bytes=html,
        html_sha256=hashlib.sha256(html).hexdigest(),
        screenshot_path=Path("/tmp/test.png"),
        screenshot_sha256="abc123",
        headers_sent={"User-Agent": "Test"},
        trace_id="trace1",
        fetched_at=datetime.now(timezone.utc),
        response_time_ms=200,
        status=status,
    )


def test_raw_capture_html_sha256_matches():
    cap = _dummy_capture()
    assert cap.html_sha256 == hashlib.sha256(cap.html_bytes).hexdigest()


def test_raw_capture_screenshot_required_field():
    cap = _dummy_capture()
    assert cap.screenshot_path is not None


def test_raw_capture_failed_still_has_fields():
    cap = _dummy_capture(status=CaptureStatus.FETCH_ERROR)
    assert cap.status == CaptureStatus.FETCH_ERROR
    assert cap.capture_id is not None


def test_dom_subtree_hashes_composite_null_when_all_null():
    h = DOMSubtreeHashes()
    assert h.composite is None


def test_offer_observation_null_price_allowed():
    obs = OfferObservation(
        observation_id="o1",
        capture_id="c1",
        experiment_id="exp1",
        country="CN",
        sample_index=0,
        screenshot_path=Path("/tmp/test.png"),
        screenshot_sha256="abc",
        extracted_at=datetime.now(timezone.utc),
    )
    assert obs.price.amount is None


def test_experiment_plan_screenshot_required_by_default():
    plan = ExperimentPlan(
        experiment_id="exp1",
        target_url_template="https://example.com",
        countries=["CN", "US"],
        fingerprint_profile=FingerprintProfile(
            user_agent="TestAgent/1.0",
            accept_language="en-US",
        ),
    )
    assert plan.screenshot_policy.required is True


def test_experiment_plan_fills_regulatory_context_records():
    plan = ExperimentPlan(
        experiment_id="exp-policy",
        target_url_template="https://example.com",
        countries=["SG", "US", "GB"],
        fingerprint_profile=FingerprintProfile(
            user_agent="TestAgent/1.0",
            accept_language="en-US",
        ),
        study_design=StudyDesignMetadata(
            study_phase="time_stability",
            time_window_label="24h repeat",
            longitudinal_anchor_experiment_id="grand-luxe-baseline",
        ),
    )

    by_country = {
        record.country_code: record for record in plan.regulatory_context_records
    }
    assert by_country["SG"].regulatory_strength == "reference"
    assert by_country["US"].regulatory_strength == "transitional"
    assert by_country["GB"].regulatory_strength == "strong"
    assert plan.study_design.time_window_label == "24h_repeat"


def test_disparity_report_n_failed_preserved():
    agg = CountryAggregate(
        country="CN",
        n_success=8,
        n_failed=2,
        price_amounts=[100.0] * 8,
    )
    assert agg.n_failed == 2
