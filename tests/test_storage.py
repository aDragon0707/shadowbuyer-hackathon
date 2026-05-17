"""Evidence storage integrity tests.

Core assertions:
1. SHA-256 is computed correctly and matches declared value.
2. manifest.json is valid JSON and its own SHA-256 is accurate.
3. audit.jsonl is strictly append-only — no overwrites, no reordering.
4. Failed captures are recorded, not silently dropped.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from shadowbuyer.models.capture import CaptureStatus, RawCapture
from shadowbuyer.models.extraction import ExtractionResult, OfferObservation
from shadowbuyer.storage.evidence import (
    append_audit_event,
    persist_capture,
    write_manifest,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _make_capture(
    country: str = "CN",
    html: bytes = b"<html>test</html>",
    status: CaptureStatus = CaptureStatus.SUCCESS,
    capture_id: str | None = None,
) -> RawCapture:
    return RawCapture(
        capture_id=capture_id or str(uuid.uuid4()),
        task_id="t1",
        experiment_id="exp1",
        country=country,
        sample_index=0,
        target_url="https://example.com",
        html_bytes=html,
        html_sha256=_sha256_bytes(html),
        screenshot_path=Path("/tmp/test.png"),
        screenshot_sha256="deadbeef" * 8,
        headers_sent={"User-Agent": "TestAgent/1.0", "Accept-Language": "en-US"},
        trace_id="trace-abc-123",
        fetched_at=datetime.now(timezone.utc),
        response_time_ms=142,
        status=status,
        http_status_code=200 if status == CaptureStatus.SUCCESS else 403,
        error_detail=None if status == CaptureStatus.SUCCESS else "HTTP 403 blocked",
    )


# ---------------------------------------------------------------------------
# SHA-256 correctness
# ---------------------------------------------------------------------------

class TestSHA256Correctness:

    def test_persist_capture_html_on_disk_matches_declared_sha256(self, tmp_path):
        html = b"<html><body><strong>CNY 888</strong></body></html>"
        cap = _make_capture(html=html)
        html_path = persist_capture(cap, tmp_path)

        on_disk = html_path.read_bytes()
        assert on_disk == html, "Bytes on disk must be identical to input"
        assert _sha256_bytes(on_disk) == cap.html_sha256, (
            "SHA-256 on disk must match declared html_sha256"
        )

    def test_manifest_sha256_is_self_consistent(self, tmp_path):
        cap = _make_capture()
        manifest_path, returned_sha = write_manifest([cap], [], "exp1", tmp_path)

        actual_sha = _sha256_bytes(manifest_path.read_bytes())
        assert returned_sha == actual_sha, (
            "write_manifest returned SHA-256 does not match actual file content"
        )

    def test_manifest_sha256_changes_when_capture_differs(self, tmp_path):
        cap_a = _make_capture(html=b"<html>price 888</html>", capture_id="cap-a")
        cap_b = _make_capture(html=b"<html>price 1288</html>", capture_id="cap-b")

        _, sha_a = write_manifest([cap_a], [], "exp_a", tmp_path / "a")
        _, sha_b = write_manifest([cap_b], [], "exp_b", tmp_path / "b")

        assert sha_a != sha_b, "Different capture content must produce different manifest SHA-256"

    def test_html_sha256_tamper_detection(self, tmp_path):
        """Simulate tampered HTML on disk and verify mismatch is detectable."""
        cap = _make_capture(html=b"<html>original</html>")
        html_path = persist_capture(cap, tmp_path)

        # Tamper with the file
        html_path.write_bytes(b"<html>TAMPERED</html>")

        tampered_sha = _sha256_bytes(html_path.read_bytes())
        assert tampered_sha != cap.html_sha256, (
            "Tampered file must produce a different SHA-256 than declared"
        )


# ---------------------------------------------------------------------------
# Append-only audit log
# ---------------------------------------------------------------------------

class TestAuditLogAppendOnly:

    def test_events_accumulate_in_order(self, tmp_path):
        log = tmp_path / "audit.jsonl"
        events = [
            ("experiment_start", {"experiment_id": "exp1"}),
            ("capture_recorded", {"capture_id": "c1", "country": "CN"}),
            ("capture_recorded", {"capture_id": "c2", "country": "US"}),
            ("experiment_complete", {"experiment_id": "exp1", "report_id": "r1"}),
        ]
        for event_type, payload in events:
            append_audit_event(event_type, payload, log)

        lines = log.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 4, f"Expected 4 events, got {len(lines)}"

        parsed = [json.loads(l) for l in lines]
        assert parsed[0]["event_type"] == "experiment_start"
        assert parsed[3]["event_type"] == "experiment_complete"

    def test_each_event_has_unique_event_id(self, tmp_path):
        log = tmp_path / "audit.jsonl"
        for i in range(10):
            append_audit_event("tick", {"i": i}, log)

        ids = [json.loads(l)["event_id"] for l in log.read_text().strip().split("\n")]
        assert len(set(ids)) == 10, "Every audit event must have a unique event_id"

    def test_each_event_has_timestamp(self, tmp_path):
        log = tmp_path / "audit.jsonl"
        append_audit_event("check", {"x": 1}, log)
        event = json.loads(log.read_text().strip())
        assert "ts" in event, "Every audit event must have a timestamp"
        assert event["ts"], "Timestamp must not be empty"

    def test_append_never_truncates_existing_content(self, tmp_path):
        log = tmp_path / "audit.jsonl"
        append_audit_event("first", {"v": 1}, log)
        first_content = log.read_text()

        append_audit_event("second", {"v": 2}, log)
        full_content = log.read_text()

        assert full_content.startswith(first_content.rstrip()), (
            "Appending a new event must not truncate previous content"
        )

    def test_50_events_all_parseable(self, tmp_path):
        log = tmp_path / "audit.jsonl"
        for i in range(50):
            append_audit_event("stress", {"seq": i, "country": "CN" if i % 2 == 0 else "US"}, log)

        lines = log.read_text().strip().split("\n")
        assert len(lines) == 50
        for i, line in enumerate(lines):
            event = json.loads(line)
            assert event["seq"] == i, f"Event {i} out of order"


# ---------------------------------------------------------------------------
# Manifest integrity
# ---------------------------------------------------------------------------

class TestManifestIntegrity:

    def test_manifest_contains_all_captures(self, tmp_path):
        captures = [_make_capture(country=c) for c in ["CN", "US", "DE"]]
        manifest_path, _ = write_manifest(captures, [], "exp1", tmp_path)
        data = json.loads(manifest_path.read_bytes())
        assert len(data["captures"]) == 3

    def test_manifest_records_screenshot_path_per_capture(self, tmp_path):
        cap = _make_capture()
        manifest_path, _ = write_manifest([cap], [], "exp1", tmp_path)
        data = json.loads(manifest_path.read_bytes())
        entry = data["captures"][0]
        assert "screenshot_path" in entry
        assert "screenshot_sha256" in entry

    def test_manifest_records_target_block_crop_when_present(self, tmp_path):
        crop = tmp_path / "target-block.png"
        crop.write_bytes(b"crop")
        cap = _make_capture()
        cap.target_block_screenshot_path = crop
        cap.target_block_screenshot_sha256 = _sha256_bytes(b"crop")

        manifest_path, _ = write_manifest([cap], [], "exp1", tmp_path)
        data = json.loads(manifest_path.read_bytes())
        entry = data["captures"][0]

        assert entry["target_block_screenshot_path"] == str(crop)
        assert entry["target_block_screenshot_sha256"] == _sha256_bytes(b"crop")
        assert entry["target_block_screenshot_verified"] is True

    def test_manifest_records_failed_captures_too(self, tmp_path):
        """Failed captures must appear in manifest — never silently dropped."""
        cap_ok = _make_capture(country="CN", status=CaptureStatus.SUCCESS)
        cap_fail = _make_capture(country="US", status=CaptureStatus.BLOCKED)

        manifest_path, _ = write_manifest([cap_ok, cap_fail], [], "exp1", tmp_path)
        data = json.loads(manifest_path.read_bytes())

        statuses = {c["capture_id"]: c["status"] for c in data["captures"]}
        assert statuses[cap_fail.capture_id] == "blocked", (
            "Failed capture must appear in manifest with its actual status"
        )

    def test_manifest_experiment_id_matches(self, tmp_path):
        cap = _make_capture()
        manifest_path, _ = write_manifest([cap], [], "exp_test_123", tmp_path)
        data = json.loads(manifest_path.read_bytes())
        assert data["experiment_id"] == "exp_test_123"

    def test_manifest_with_observations(self, tmp_path):
        cap = _make_capture()
        obs = OfferObservation(
            observation_id="obs-1",
            capture_id=cap.capture_id,
            experiment_id="exp1",
            country="CN",
            sample_index=0,
            screenshot_path=Path("/tmp/test.png"),
            screenshot_sha256="abc",
            extracted_at=datetime.now(timezone.utc),
        )
        manifest_path, _ = write_manifest([cap], [obs], "exp1", tmp_path)
        data = json.loads(manifest_path.read_bytes())
        assert len(data["observations"]) == 1
        assert data["observations"][0]["observation_id"] == "obs-1"

    def test_manifest_binds_extracted_price_into_integrity_hash(self, tmp_path):
        extraction = ExtractionResult(
            extraction_id="ext-1",
            capture_id="cap-1",
            experiment_id="exp1",
            proxy_country="US",
            sample_index=0,
            raw_currency="USD",
            raw_price=5220.0,
            normalized_usd_price=5220.0,
            gross_price_usd_estimate=6000.95,
            base_price_usd_estimate=5090.0,
            price_raw_text="US$5,220",
            source_hash=_sha256_bytes(b"source"),
            source_hash_kind="dom_composite_sha256",
            html_sha256=_sha256_bytes(b"html"),
            screenshot_sha256=_sha256_bytes(b"screenshot"),
        )

        manifest_path, _ = write_manifest([], [extraction], "exp1", tmp_path)
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        entry = data["observations"][0]
        price_integrity = entry["price_integrity"]
        hash_inputs = price_integrity["hash_inputs"]
        expected = hashlib.sha256(
            json.dumps(
                hash_inputs,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        assert hash_inputs["raw_price"] == 5220.0
        assert hash_inputs["gross_price_usd_estimate"] == 6000.95
        assert price_integrity["price_integrity_hash"] == expected
        assert entry["price_integrity_hash"] == expected
