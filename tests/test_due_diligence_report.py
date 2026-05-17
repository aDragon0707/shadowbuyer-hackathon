"""Due-diligence Markdown generator tests."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from scripts.make_due_diligence_report import write_due_diligence_markdown
from shadowbuyer.models.capture import CaptureStatus, RawCapture
from shadowbuyer.models.extraction import ExtractionResult
from shadowbuyer.models.metadata import GeoPreflightRecord
from shadowbuyer.storage.evidence import EvidenceManager, write_manifest


def test_due_diligence_report_verifies_manifest_price_and_visual_qa(tmp_path: Path) -> None:
    artifacts_root = tmp_path / "artifacts"
    experiment_id = "dd-exp"
    screenshot_path = artifacts_root / "runs" / experiment_id / "US" / "cap-1.png"
    crop_path = artifacts_root / "runs" / experiment_id / "US" / "cap-1.target_block.png"
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    screenshot_path.write_bytes(b"screenshot")
    crop_path.write_bytes(b"crop")
    html = b"<html><body>Price US$5,220</body></html>"

    raw_capture = RawCapture(
        capture_id="cap-1",
        task_id="task-1",
        experiment_id=experiment_id,
        country="US",
        target_region="atherton_high_income",
        target_postal_code="94027",
        audit_group_key="US_94027_atherton_high_income",
        sample_index=0,
        target_url="https://example.com/hotel",
        html_bytes=html,
        html_sha256=_sha256(html),
        screenshot_path=screenshot_path,
        screenshot_sha256=_sha256(b"screenshot"),
        target_block_screenshot_path=crop_path,
        target_block_screenshot_sha256=_sha256(b"crop"),
        headers_sent={"User-Agent": "DDTest/1.0"},
        trace_id="trace-dd",
        fetched_at=datetime.now(timezone.utc),
        response_time_ms=10,
        status=CaptureStatus.SUCCESS,
        http_status_code=200,
    )
    capture = EvidenceManager(artifacts_root).store_capture(raw_capture)
    extraction = ExtractionResult(
        extraction_id="ext-1",
        capture_id=capture.capture_id,
        experiment_id=experiment_id,
        proxy_country="US",
        target_region="atherton_high_income",
        target_postal_code="94027",
        audit_group_key="US_94027_atherton_high_income",
        sample_index=0,
        raw_currency="USD",
        raw_price=5220.0,
        normalized_usd_price=5220.0,
        gross_price_usd_estimate=6000.95,
        base_price_usd_estimate=5090.0,
        price_raw_text="US$5,220",
        target_block_screenshot_path=crop_path,
        target_block_screenshot_sha256=_sha256(b"crop"),
        source_hash="b" * 64,
        source_hash_kind="dom_composite_sha256",
        html_sha256=capture.html_sha256,
        screenshot_sha256=capture.screenshot_sha256,
    )
    write_manifest(
        [capture],
        [extraction],
        experiment_id,
        artifacts_root,
        geo_preflight_records=[
            GeoPreflightRecord(
                expected_country="US",
                observed_country="US",
                expected_postal_code="94027",
                target_region="atherton_high_income",
                audit_group_key="US_94027_atherton_high_income",
                passed=True,
            )
        ],
    )
    report_path = artifacts_root / "runs" / experiment_id / "report_test.json"
    report_path.write_text(
        json.dumps(
            {
                "condition_equivalence": {
                    "evaluated": True,
                    "equivalent": False,
                    "blocking_fields": ["taxes_fees_included_excluded"],
                    "checks": [],
                }
            }
        ),
        encoding="utf-8",
    )

    markdown_path = write_due_diligence_markdown(
        experiment_id,
        artifacts_root=artifacts_root,
    )
    markdown = markdown_path.read_text(encoding="utf-8")

    assert "Price integrity hash" in markdown
    assert "1/1 observation(s)" in markdown
    assert "taxes_fees_included_excluded" in markdown
    assert markdown_path.with_suffix(markdown_path.suffix + ".sha256").exists()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
