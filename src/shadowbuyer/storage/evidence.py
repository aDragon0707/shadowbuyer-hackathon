"""Tamper-evident evidence persistence for Booking audit runs.

This module is the side-effect boundary for local artifacts:

* raw HTML bytes from capture workers
* capture and extraction JSON sidecars
* report JSON artifacts
* manifest JSON files with HTML/screenshot SHA-256 summaries
* append-only JSONL audit events

It never writes to Neo4j and it never rewrites an artifact with different
content. If a target filename already contains different bytes, a unique
filename is chosen instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Sequence

from pydantic import BaseModel

from shadowbuyer.models.capture import (
    CaptureResult,
    CaptureStatus,
    RawCapture,
    compute_content_hash,
)
from shadowbuyer.models.extraction import ExtractionResult, OfferObservation
from shadowbuyer.models.metadata import (
    DueDiligenceChecklistItem,
    FXRateRecord,
    GeoPreflightRecord,
    RegulatoryContextRecord,
    StudyDesignMetadata,
)
from shadowbuyer.models.report import DisparityReport

logger = logging.getLogger(__name__)

SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


class EvidenceIntegrityError(RuntimeError):
    """Raised when stored evidence bytes contradict declared hashes."""


def sha256_bytes(data: bytes) -> str:
    """Return the SHA-256 hex digest for bytes."""

    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Return the SHA-256 hex digest for an existing file."""

    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


# Backward-compatible private helpers used by older tests/imports.
_sha256_bytes = sha256_bytes
_sha256_path = sha256_path


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp() -> str:
    return _utc_now().strftime("%Y%m%dT%H%M%S%fZ")


def _is_sha256(value: str | None) -> bool:
    return bool(value and SHA256_RE.fullmatch(value))


def _enum_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    return value


def _model_to_jsonable(value: Any) -> Any:
    """Convert Pydantic/path/datetime/enum values to JSON-safe objects."""

    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): _model_to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_model_to_jsonable(v) for v in value]
    return value


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        _model_to_jsonable(payload),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")


def _jsonl_line(record: dict[str, Any]) -> str:
    return json.dumps(
        _model_to_jsonable(record),
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
    )


def _unique_variant(path: Path, digest: str, attempt: int) -> Path:
    suffix = f"_{digest[:12]}_{attempt}"
    return path.with_name(f"{path.stem}{suffix}{path.suffix}")


def _write_bytes_once(path: Path, data: bytes) -> Path:
    """Write bytes without overwriting different existing content."""

    # CEO 学习点：这是“不可篡改证据链”的文件系统版本。
    # 同名同内容直接复用；同名不同内容另起带 hash 的文件名，绝不覆盖旧证据。
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = sha256_bytes(data)
    candidate = path
    attempt = 0

    while True:
        if candidate.exists():
            try:
                if sha256_path(candidate) == digest:
                    return candidate
            except OSError:
                pass
            attempt += 1
            candidate = _unique_variant(path, digest, attempt)
            continue

        try:
            with candidate.open("xb") as fh:
                fh.write(data)
            return candidate
        except FileExistsError:
            attempt += 1
            candidate = _unique_variant(path, digest, attempt)


def _verify_file_hash(path: Path | None, expected_sha256: str | None) -> tuple[bool, str | None]:
    """Return (verified, actual_sha256) without inventing missing evidence."""

    if path is None or not path.exists() or not path.is_file():
        return False, None
    actual = sha256_path(path)
    if not _is_sha256(expected_sha256):
        return False, actual
    return actual == expected_sha256.lower(), actual


def _capture_dir(artifacts_root: Path, experiment_id: str, country: str) -> Path:
    return artifacts_root / "runs" / experiment_id / country.upper()


def _run_dir(artifacts_root: Path, experiment_id: str) -> Path:
    return artifacts_root / "runs" / experiment_id


class EvidenceStore:
    """Persist capture/extraction/report artifacts under one artifact root."""

    def __init__(
        self,
        artifacts_root: Path,
        audit_log_path: Path | None = None,
    ) -> None:
        self.artifacts_root = Path(artifacts_root)
        self.audit_log_path = audit_log_path

    def store_capture(self, capture: RawCapture | CaptureResult) -> CaptureResult:
        """Persist one capture and return the verified CaptureResult contract."""

        if isinstance(capture, CaptureResult):
            self.persist_capture_result(capture)
            return capture

        result = self.persist_raw_capture(capture)
        if result is None:
            raise EvidenceIntegrityError(
                f"capture {capture.capture_id} was persisted but is not clean "
                "CaptureResult evidence"
            )
        return result

    def persist_raw_capture(self, capture: RawCapture) -> CaptureResult | None:
        """Persist RawCapture HTML and metadata.

        Returns a CaptureResult only when both HTML and screenshot hashes can be
        verified. Failed or visually unverified captures are still written as
        sidecar metadata and should remain in manifests, but they are not
        promoted to clean CaptureResult evidence.
        """

        html_actual = sha256_bytes(capture.html_bytes)
        if capture.html_sha256.lower() != html_actual:
            raise EvidenceIntegrityError(
                "RawCapture HTML SHA-256 mismatch for "
                f"{capture.capture_id}: declared={capture.html_sha256} actual={html_actual}"
            )

        base_dir = _capture_dir(self.artifacts_root, capture.experiment_id, capture.country)
        requested_html_path = capture.html_path or base_dir / f"{capture.capture_id}.html"
        html_path = _write_bytes_once(Path(requested_html_path), capture.html_bytes)
        capture.html_path = html_path

        screenshot_verified, screenshot_actual = _verify_file_hash(
            capture.screenshot_path,
            capture.screenshot_sha256,
        )
        target_block_screenshot_verified, target_block_screenshot_actual = _verify_file_hash(
            capture.target_block_screenshot_path,
            capture.target_block_screenshot_sha256,
        )
        html_verified, _ = _verify_file_hash(html_path, capture.html_sha256)

        sidecar_payload = {
            "schema_version": "capture-raw-v1",
            "evidence_verified": html_verified and screenshot_verified,
            "clean_evidence": (
                html_verified
                and screenshot_verified
                and _enum_value(capture.status) == CaptureStatus.SUCCESS.value
            ),
            "html_verified": html_verified,
            "screenshot_verified": screenshot_verified,
            "screenshot_sha256_actual": screenshot_actual,
            "target_block_screenshot_verified": target_block_screenshot_verified,
            "target_block_screenshot_sha256_actual": target_block_screenshot_actual,
            "capture_attempts": _model_to_jsonable(capture.capture_attempts),
            "capture": capture,
        }
        self._write_json_artifact(
            base_dir / f"{capture.capture_id}.raw_capture.json",
            sidecar_payload,
        )

        if not screenshot_verified:
            logger.warning(
                "Capture %s persisted without verified screenshot evidence; "
                "it must not be treated as clean evidence",
                capture.capture_id,
            )
            self._append_optional_audit_event(
                "raw_capture_persisted",
                {
                    "capture_id": capture.capture_id,
                    "experiment_id": capture.experiment_id,
                    "country": capture.country,
                    "status": _enum_value(capture.status),
                    "html_path": str(html_path),
                    "html_sha256": capture.html_sha256,
                    "screenshot_path": str(capture.screenshot_path),
                    "screenshot_sha256": capture.screenshot_sha256,
                    "target_block_screenshot_path": (
                        str(capture.target_block_screenshot_path)
                        if capture.target_block_screenshot_path
                        else None
                    ),
                    "target_block_screenshot_sha256": (
                        capture.target_block_screenshot_sha256
                    ),
                    "target_block_screenshot_verified": (
                        target_block_screenshot_verified
                    ),
                    "capture_attempts": _model_to_jsonable(capture.capture_attempts),
                    "html_verified": html_verified,
                    "screenshot_verified": screenshot_verified,
                    "clean_evidence": False,
                },
            )
            return None

        result = CaptureResult(
            capture_id=capture.capture_id,
            experiment_id=capture.experiment_id,
            country=capture.country,
            target_region=capture.target_region,
            target_postal_code=capture.target_postal_code,
            audit_group_key=capture.audit_group_key,
            sample_index=capture.sample_index,
            target_url=capture.target_url,
            html_path=html_path,
            screenshot_path=capture.screenshot_path,
            target_block_screenshot_path=capture.target_block_screenshot_path,
            html_sha256=capture.html_sha256,
            screenshot_sha256=capture.screenshot_sha256,
            target_block_screenshot_sha256=capture.target_block_screenshot_sha256,
            content_hash=compute_content_hash(
                capture.html_sha256,
                capture.screenshot_sha256,
            ),
            dom_subtree_hashes=capture.dom_subtree_hashes,
            headers_sent=capture.headers_sent,
            trace_id=capture.trace_id,
            status=capture.status,
            captured_at=capture.fetched_at,
            response_time_ms=capture.response_time_ms,
            http_status_code=capture.http_status_code,
            dispatch_jitter_ms=capture.dispatch_jitter_ms,
            capture_attempts=capture.capture_attempts,
        )
        self.persist_capture_result(result)
        return result

    def persist_capture_result(self, capture: CaptureResult) -> Path:
        """Persist a CaptureResult JSON sidecar after hash verification."""

        html_verified, html_actual = _verify_file_hash(capture.html_path, capture.html_sha256)
        screenshot_verified, screenshot_actual = _verify_file_hash(
            capture.screenshot_path,
            capture.screenshot_sha256,
        )
        target_block_path = capture.target_block_screenshot_path
        target_block_sha = capture.target_block_screenshot_sha256
        if target_block_path or target_block_sha:
            target_block_verified, target_block_actual = _verify_file_hash(
                target_block_path,
                target_block_sha,
            )
            if not target_block_verified:
                raise EvidenceIntegrityError(
                    "CaptureResult target-block screenshot SHA-256 mismatch for "
                    f"{capture.capture_id}: target_block_actual={target_block_actual}"
                )
        if not html_verified or not screenshot_verified:
            raise EvidenceIntegrityError(
                "CaptureResult artifact hash verification failed for "
                f"{capture.capture_id}: html_actual={html_actual} "
                f"screenshot_actual={screenshot_actual}"
            )

        payload = {
            "schema_version": "capture-result-v1",
            "evidence_verified": True,
            "clean_evidence": _enum_value(capture.status) == CaptureStatus.SUCCESS.value,
            "capture": capture,
        }
        path = _capture_dir(
            self.artifacts_root,
            capture.experiment_id,
            capture.country,
        ) / f"{capture.capture_id}.capture_result.json"
        written = self._write_json_artifact(path, payload)
        self._append_optional_audit_event(
            "capture_result_recorded",
            _capture_audit_payload(capture, clean_evidence=payload["clean_evidence"]),
        )
        return written

    def persist_extraction_result(self, extraction: ExtractionResult) -> Path:
        """Persist an ExtractionResult JSON artifact with provenance intact."""

        if extraction.screenshot_path and extraction.screenshot_sha256:
            verified, actual = _verify_file_hash(
                extraction.screenshot_path,
                extraction.screenshot_sha256,
            )
            if not verified:
                raise EvidenceIntegrityError(
                    "ExtractionResult screenshot SHA-256 mismatch for "
                    f"{extraction.extraction_id}: actual={actual}"
                )
        if extraction.target_block_screenshot_path or extraction.target_block_screenshot_sha256:
            verified, actual = _verify_file_hash(
                extraction.target_block_screenshot_path,
                extraction.target_block_screenshot_sha256,
            )
            if not verified:
                raise EvidenceIntegrityError(
                    "ExtractionResult target-block screenshot SHA-256 mismatch for "
                    f"{extraction.extraction_id}: actual={actual}"
                )

        path = (
            _run_dir(self.artifacts_root, extraction.experiment_id)
            / "extractions"
            / f"{extraction.extraction_id}.extraction_result.json"
        )
        written = self._write_json_artifact(
            path,
            {
                "schema_version": "extraction-result-v1",
                "extraction": extraction,
            },
        )
        self._append_optional_audit_event(
            "extraction_result_recorded",
            {
                "extraction_id": extraction.extraction_id,
                "capture_id": extraction.capture_id,
                "experiment_id": extraction.experiment_id,
                "target_region": extraction.target_region,
                "target_postal_code": extraction.target_postal_code,
                "audit_group_key": extraction.audit_group_key,
                "raw_currency": extraction.raw_currency,
                "raw_price": extraction.raw_price,
                "normalized_usd_price": extraction.normalized_usd_price,
                "included_mandatory_fees_raw": extraction.included_mandatory_fees_raw,
                "included_mandatory_fees_usd": extraction.included_mandatory_fees_usd,
                "excluded_mandatory_fees_raw": extraction.excluded_mandatory_fees_raw,
                "excluded_mandatory_fees_usd": extraction.excluded_mandatory_fees_usd,
                "gross_price_raw_estimate": extraction.gross_price_raw_estimate,
                "gross_price_usd_estimate": extraction.gross_price_usd_estimate,
                "tax_fee_adjustment_note": extraction.tax_fee_adjustment_note,
                "base_price_raw_estimate": extraction.base_price_raw_estimate,
                "base_price_usd_estimate": extraction.base_price_usd_estimate,
                "base_price_adjustment_note": extraction.base_price_adjustment_note,
                "target_room_title": extraction.target_room_title,
                "matched_room_title": extraction.matched_room_title,
                "offer_block_sha256": extraction.offer_block_sha256,
                "offer_block_match_status": extraction.offer_block_match_status,
                "target_block_screenshot_path": (
                    str(extraction.target_block_screenshot_path)
                    if extraction.target_block_screenshot_path
                    else None
                ),
                "target_block_screenshot_sha256": (
                    extraction.target_block_screenshot_sha256
                ),
                "source_hash": extraction.source_hash,
                "source_hash_kind": extraction.source_hash_kind,
                "artifact_path": str(written),
            },
        )
        return written

    def persist_offer_observation(self, observation: OfferObservation) -> Path:
        """Persist an OfferObservation JSON artifact for current reviewer output."""

        path = (
            _run_dir(self.artifacts_root, observation.experiment_id)
            / "observations"
            / f"{observation.observation_id}.offer_observation.json"
        )
        written = self._write_json_artifact(
            path,
            {
                "schema_version": "offer-observation-v1",
                "observation": observation,
            },
        )
        self._append_optional_audit_event(
            "offer_observation_recorded",
            {
                "observation_id": observation.observation_id,
                "capture_id": observation.capture_id,
                "experiment_id": observation.experiment_id,
                "country": observation.country,
                "artifact_path": str(written),
            },
        )
        return written

    def persist_report(self, report: DisparityReport) -> Path:
        """Persist a report JSON artifact and attach its SHA-256 to the model."""

        report_dir = _run_dir(self.artifacts_root, report.experiment_id)
        report_path = report_dir / f"report_{report.report_id}_{_stamp()}.json"

        # The hash is over the immutable artifact bytes, so report_sha256 is not
        # embedded into the artifact being hashed.
        payload_model = report.model_copy(update={"report_sha256": None})
        data = payload_model.model_dump(mode="json")
        written = _write_bytes_once(report_path, _json_bytes(data))
        digest = sha256_path(written)
        report.report_sha256 = digest
        _write_bytes_once(written.with_suffix(written.suffix + ".sha256"), digest.encode("ascii"))
        self._append_optional_audit_event(
            "report_recorded",
            {
                "report_id": report.report_id,
                "experiment_id": report.experiment_id,
                "report_path": str(written),
                "report_sha256": digest,
            },
        )
        logger.info("Report written: %s (sha256=%s)", written, digest)
        return written

    def write_manifest(
        self,
        captures: Sequence[RawCapture | CaptureResult],
        observations: Sequence[OfferObservation | ExtractionResult],
        experiment_id: str,
        *,
        report: DisparityReport | None = None,
        geo_preflight_records: Sequence[GeoPreflightRecord | dict[str, Any]] | None = None,
        fx_rate_records: Sequence[FXRateRecord | dict[str, Any]] | None = None,
        study_design: StudyDesignMetadata | dict[str, Any] | None = None,
        regulatory_context_records: Sequence[RegulatoryContextRecord | dict[str, Any]] | None = None,
        due_diligence_checklist: Sequence[DueDiligenceChecklistItem | dict[str, Any]] | None = None,
    ) -> tuple[Path, str]:
        """Write a manifest JSON file and a .sha256 sidecar.

        The manifest records every capture supplied to it, including failed or
        visually unverified samples. Verification flags make dirty evidence
        explicit instead of silently promoting it to clean evidence.
        """

        # Manifest 是一次实验的“总账”：clean、dirty、hash、报告、FX、geo preflight 都汇到这里。
        run_dir = _run_dir(self.artifacts_root, experiment_id)
        manifest_path = run_dir / f"evidence_manifest_{_stamp()}_{uuid.uuid4().hex[:8]}.json"
        geo_records = list(geo_preflight_records or [])
        fx_records = list(fx_rate_records or [])
        regulatory_records = list(regulatory_context_records or [])
        diligence_items = list(due_diligence_checklist or [])
        payload = {
            "schema_version": "evidence-manifest-v1",
            "experiment_id": experiment_id,
            "generated_at": _utc_now().isoformat(),
            "artifact_root": str(self.artifacts_root),
            "geo_preflight_records": _model_to_jsonable(geo_records),
            "fx_rate_records": _model_to_jsonable(fx_records),
            "study_design": _model_to_jsonable(study_design),
            "regulatory_context_records": _model_to_jsonable(regulatory_records),
            "due_diligence_checklist": _model_to_jsonable(diligence_items),
            "summary": {
                "n_captures": len(captures),
                "n_observations": len(observations),
                "n_failed_or_unverified": sum(
                    1 for capture in captures if not _capture_is_clean(capture)
                ),
                "geo_preflight_record_count": len(geo_records),
                "fx_rate_record_count": len(fx_records),
                "regulatory_context_record_count": len(regulatory_records),
                "due_diligence_item_count": len(diligence_items),
            },
            "captures": [_capture_manifest_entry(capture) for capture in captures],
            "observations": [
                _observation_manifest_entry(observation) for observation in observations
            ],
            "report": _report_manifest_entry(report) if report else None,
        }
        written = _write_bytes_once(manifest_path, _json_bytes(payload))
        digest = sha256_path(written)
        _write_bytes_once(written.with_suffix(written.suffix + ".sha256"), digest.encode("ascii"))
        self._append_optional_audit_event(
            "manifest_recorded",
            {
                "experiment_id": experiment_id,
                "manifest_path": str(written),
                "manifest_sha256": digest,
                "n_captures": len(captures),
                "n_observations": len(observations),
                "n_failed_or_unverified": payload["summary"]["n_failed_or_unverified"],
            },
        )
        return written, digest

    def append_audit_event(self, event_type: str, payload: dict[str, Any]) -> None:
        """Append one JSONL audit event if this store has an audit log path."""

        if self.audit_log_path is None:
            raise ValueError("audit_log_path is required for append_audit_event")
        append_audit_event(event_type, payload, self.audit_log_path)

    def _write_json_artifact(self, path: Path, payload: dict[str, Any]) -> Path:
        return _write_bytes_once(path, _json_bytes(payload))

    def _append_optional_audit_event(
        self,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        if self.audit_log_path is not None:
            append_audit_event(event_type, payload, self.audit_log_path)


def _capture_is_clean(capture: RawCapture | CaptureResult) -> bool:
    status = _enum_value(getattr(capture, "status", None))
    html_path = getattr(capture, "html_path", None)
    screenshot_path = getattr(capture, "screenshot_path", None)
    target_block_screenshot_path = getattr(capture, "target_block_screenshot_path", None)
    html_sha = getattr(capture, "html_sha256", None)
    screenshot_sha = getattr(capture, "screenshot_sha256", None)
    target_block_screenshot_sha = getattr(capture, "target_block_screenshot_sha256", None)
    html_verified, _ = _verify_file_hash(Path(html_path) if html_path else None, html_sha)
    screenshot_verified, _ = _verify_file_hash(
        Path(screenshot_path) if screenshot_path else None,
        screenshot_sha,
    )
    target_block_screenshot_verified = True
    if target_block_screenshot_path or target_block_screenshot_sha:
        target_block_screenshot_verified, _ = _verify_file_hash(
            Path(target_block_screenshot_path) if target_block_screenshot_path else None,
            target_block_screenshot_sha,
        )
    return status == CaptureStatus.SUCCESS.value and html_verified and screenshot_verified


def _capture_manifest_entry(capture: RawCapture | CaptureResult) -> dict[str, Any]:
    html_path = getattr(capture, "html_path", None)
    screenshot_path = getattr(capture, "screenshot_path", None)
    target_block_screenshot_path = getattr(capture, "target_block_screenshot_path", None)
    html_sha = getattr(capture, "html_sha256", None)
    screenshot_sha = getattr(capture, "screenshot_sha256", None)
    target_block_screenshot_sha = getattr(capture, "target_block_screenshot_sha256", None)
    html_verified, html_actual = _verify_file_hash(Path(html_path) if html_path else None, html_sha)
    screenshot_verified, screenshot_actual = _verify_file_hash(
        Path(screenshot_path) if screenshot_path else None,
        screenshot_sha,
    )
    target_block_screenshot_verified = False
    target_block_screenshot_actual = None
    if target_block_screenshot_path or target_block_screenshot_sha:
        target_block_screenshot_verified, target_block_screenshot_actual = _verify_file_hash(
            Path(target_block_screenshot_path) if target_block_screenshot_path else None,
            target_block_screenshot_sha,
        )

    return {
        "capture_id": getattr(capture, "capture_id"),
        "experiment_id": getattr(capture, "experiment_id"),
        "country": getattr(capture, "country"),
        "target_region": getattr(capture, "target_region", None),
        "target_postal_code": getattr(capture, "target_postal_code", None),
        "audit_group_key": getattr(capture, "audit_group_key", None),
        "sample_index": getattr(capture, "sample_index"),
        "target_url": getattr(capture, "target_url", None),
        "status": _enum_value(getattr(capture, "status", None)),
        "html_path": str(html_path) if html_path else None,
        "html_sha256": html_sha,
        "html_sha256_actual": html_actual,
        "html_verified": html_verified,
        "screenshot_path": str(screenshot_path) if screenshot_path else None,
        "screenshot_sha256": screenshot_sha,
        "screenshot_sha256_actual": screenshot_actual,
        "screenshot_verified": screenshot_verified,
        "target_block_screenshot_path": (
            str(target_block_screenshot_path) if target_block_screenshot_path else None
        ),
        "target_block_screenshot_sha256": target_block_screenshot_sha,
        "target_block_screenshot_sha256_actual": target_block_screenshot_actual,
        "target_block_screenshot_verified": target_block_screenshot_verified,
        "content_hash": getattr(capture, "content_hash", None),
        "clean_evidence": _capture_is_clean(capture),
        "dom_subtree_hashes": _model_to_jsonable(
            getattr(capture, "dom_subtree_hashes", None)
        ),
        "headers_sent": _model_to_jsonable(getattr(capture, "headers_sent", {})),
        "trace_id": getattr(capture, "trace_id", None),
        "captured_at": _model_to_jsonable(
            getattr(capture, "captured_at", getattr(capture, "fetched_at", None))
        ),
        "response_time_ms": getattr(capture, "response_time_ms", None),
        "http_status_code": getattr(capture, "http_status_code", None),
        "error_detail": getattr(capture, "error_detail", None),
        "dispatch_jitter_ms": getattr(capture, "dispatch_jitter_ms", None),
        "capture_attempts": _model_to_jsonable(
            getattr(capture, "capture_attempts", [])
        ),
    }


def _observation_manifest_entry(
    observation: OfferObservation | ExtractionResult,
) -> dict[str, Any]:
    if isinstance(observation, ExtractionResult):
        price_integrity = _price_integrity_entry(observation)
        return {
            "record_type": "extraction_result",
            "extraction_id": observation.extraction_id,
            "observation_id": observation.extraction_id,
            "capture_id": observation.capture_id,
            "experiment_id": observation.experiment_id,
            "country": observation.proxy_country,
            "target_region": observation.target_region,
            "target_postal_code": observation.target_postal_code,
            "audit_group_key": observation.audit_group_key,
            "sample_index": observation.sample_index,
            "price_value": observation.price_value,
            "currency": observation.currency,
            "raw_currency": observation.raw_currency,
            "raw_price": observation.raw_price,
            "normalized_usd_price": observation.normalized_usd_price,
            "price_raw_text": observation.price_raw_text,
            "price_basis": observation.price_basis,
            "taxes_included": observation.taxes_included,
            "taxes_fees_texts": observation.taxes_fees_texts,
            "included_mandatory_fees_raw": observation.included_mandatory_fees_raw,
            "included_mandatory_fees_usd": observation.included_mandatory_fees_usd,
            "excluded_mandatory_fees_raw": observation.excluded_mandatory_fees_raw,
            "excluded_mandatory_fees_usd": observation.excluded_mandatory_fees_usd,
            "gross_price_raw_estimate": observation.gross_price_raw_estimate,
            "gross_price_usd_estimate": observation.gross_price_usd_estimate,
            "tax_fee_adjustment_note": observation.tax_fee_adjustment_note,
            "base_price_raw_estimate": observation.base_price_raw_estimate,
            "base_price_usd_estimate": observation.base_price_usd_estimate,
            "base_price_adjustment_note": observation.base_price_adjustment_note,
            "cancellation_policy": observation.cancellation_policy,
            "breakfast_included": observation.breakfast_included,
            "condition_texts": observation.condition_texts,
            "promotion_label": observation.promotion_label,
            "promotion_texts": observation.promotion_texts,
            "room_title": observation.room_title,
            "target_room_title": observation.target_room_title,
            "matched_room_title": observation.matched_room_title,
            "offer_block_text": observation.offer_block_text,
            "offer_block_sha256": observation.offer_block_sha256,
            "offer_block_match_status": observation.offer_block_match_status,
            "offer_block_match_strategy": observation.offer_block_match_strategy,
            "source_hash": observation.source_hash,
            "source_hash_kind": observation.source_hash_kind,
            "content_hash": observation.content_hash,
            "html_sha256": observation.html_sha256,
            "screenshot_sha256": observation.screenshot_sha256,
            "screenshot_path": (
                str(observation.screenshot_path)
                if observation.screenshot_path
                else None
            ),
            "target_block_screenshot_path": (
                str(observation.target_block_screenshot_path)
                if observation.target_block_screenshot_path
                else None
            ),
            "target_block_screenshot_sha256": (
                observation.target_block_screenshot_sha256
            ),
            "dom_subtree_hashes": _model_to_jsonable(observation.dom_subtree_hashes),
            "extracted_at": observation.extracted_at.isoformat(),
            "extraction_note": observation.extraction_note,
            "price_integrity": price_integrity,
            "price_integrity_hash": price_integrity["price_integrity_hash"],
        }

    price_integrity = _price_integrity_entry(observation)
    return {
        "record_type": "offer_observation",
        "observation_id": observation.observation_id,
        "extraction_id": observation.observation_id,
        "capture_id": observation.capture_id,
        "experiment_id": observation.experiment_id,
        "country": observation.country,
        "sample_index": observation.sample_index,
        "price_value": observation.price.amount,
        "currency": observation.price.currency,
        "raw_currency": observation.price.raw_currency,
        "raw_price": observation.price.raw_price,
        "normalized_usd_price": observation.price.normalized_usd_price,
        "included_mandatory_fees_raw": observation.price.included_mandatory_fees_raw,
        "included_mandatory_fees_usd": observation.price.included_mandatory_fees_usd,
        "excluded_mandatory_fees_raw": observation.price.excluded_mandatory_fees_raw,
        "excluded_mandatory_fees_usd": observation.price.excluded_mandatory_fees_usd,
        "gross_price_raw_estimate": observation.price.gross_price_raw_estimate,
        "gross_price_usd_estimate": observation.price.gross_price_usd_estimate,
        "base_price_raw_estimate": observation.price.base_price_raw_estimate,
        "base_price_usd_estimate": observation.price.base_price_usd_estimate,
        "promotion_label": observation.conditions.promotion_label,
        "promotion_texts": observation.conditions.promotion_texts,
        "cancellation_policy": observation.conditions.cancellation_policy,
        "condition_texts": observation.conditions.condition_texts,
        "room_title": observation.room_title,
        "dom_composite_hash": observation.dom_composite_hash,
        "source_hash": observation.source_hash,
        "screenshot_path": str(observation.screenshot_path),
        "screenshot_sha256": observation.screenshot_sha256,
        "llm_used": observation.llm_used,
        "llm_model": observation.llm_model,
        "extracted_at": observation.extracted_at.isoformat(),
        "extraction_note": observation.extraction_note,
        "price_integrity": price_integrity,
        "price_integrity_hash": price_integrity["price_integrity_hash"],
    }


def _price_integrity_entry(
    observation: OfferObservation | ExtractionResult,
) -> dict[str, Any]:
    """Bind exact extracted price fields to the visual evidence hashes."""

    # 价格完整性 hash 的目的：把“抽取出来的价格”绑定回 HTML/截图/offer block。
    # 后续任何字段变化都会改变 price_integrity_hash。
    if isinstance(observation, ExtractionResult):
        hash_inputs = {
            "record_type": "extraction_result",
            "extraction_id": observation.extraction_id,
            "capture_id": observation.capture_id,
            "experiment_id": observation.experiment_id,
            "country": observation.proxy_country,
            "target_region": observation.target_region,
            "target_postal_code": observation.target_postal_code,
            "audit_group_key": observation.audit_group_key,
            "price_value": observation.price_value,
            "currency": observation.currency,
            "raw_currency": observation.raw_currency,
            "raw_price": observation.raw_price,
            "normalized_usd_price": observation.normalized_usd_price,
            "price_raw_text": observation.price_raw_text,
            "price_basis": observation.price_basis,
            "included_mandatory_fees_raw": observation.included_mandatory_fees_raw,
            "included_mandatory_fees_usd": observation.included_mandatory_fees_usd,
            "excluded_mandatory_fees_raw": observation.excluded_mandatory_fees_raw,
            "excluded_mandatory_fees_usd": observation.excluded_mandatory_fees_usd,
            "gross_price_raw_estimate": observation.gross_price_raw_estimate,
            "gross_price_usd_estimate": observation.gross_price_usd_estimate,
            "base_price_raw_estimate": observation.base_price_raw_estimate,
            "base_price_usd_estimate": observation.base_price_usd_estimate,
            "html_sha256": observation.html_sha256,
            "screenshot_sha256": observation.screenshot_sha256,
            "target_block_screenshot_sha256": (
                observation.target_block_screenshot_sha256
            ),
            "offer_block_sha256": observation.offer_block_sha256,
            "source_hash": observation.source_hash,
            "source_hash_kind": observation.source_hash_kind,
        }
    else:
        hash_inputs = {
            "record_type": "offer_observation",
            "observation_id": observation.observation_id,
            "capture_id": observation.capture_id,
            "experiment_id": observation.experiment_id,
            "country": observation.country,
            "price_value": observation.price.amount,
            "currency": observation.price.currency,
            "raw_currency": observation.price.raw_currency,
            "raw_price": observation.price.raw_price,
            "normalized_usd_price": observation.price.normalized_usd_price,
            "price_raw_text": observation.price.raw_text,
            "price_basis": observation.price.price_basis,
            "included_mandatory_fees_raw": (
                observation.price.included_mandatory_fees_raw
            ),
            "included_mandatory_fees_usd": (
                observation.price.included_mandatory_fees_usd
            ),
            "excluded_mandatory_fees_raw": (
                observation.price.excluded_mandatory_fees_raw
            ),
            "excluded_mandatory_fees_usd": (
                observation.price.excluded_mandatory_fees_usd
            ),
            "gross_price_raw_estimate": observation.price.gross_price_raw_estimate,
            "gross_price_usd_estimate": observation.price.gross_price_usd_estimate,
            "base_price_raw_estimate": observation.price.base_price_raw_estimate,
            "base_price_usd_estimate": observation.price.base_price_usd_estimate,
            "screenshot_sha256": observation.screenshot_sha256,
            "source_hash": observation.source_hash or observation.dom_composite_hash,
        }

    return {
        "schema_version": "price-integrity-v1",
        "price_integrity_hash": sha256_bytes(_json_bytes(hash_inputs)),
        "hash_inputs": hash_inputs,
    }


def _report_manifest_entry(report: DisparityReport) -> dict[str, Any]:
    return {
        "report_id": report.report_id,
        "experiment_id": report.experiment_id,
        "report_sha256": report.report_sha256,
        "evidence_manifest_path": (
            str(report.evidence_manifest_path) if report.evidence_manifest_path else None
        ),
        "evidence_manifest_sha256": report.evidence_manifest_sha256,
        "labels": [_enum_value(label) for label in report.labels],
        "generated_at": report.generated_at.isoformat(),
        "geo_preflight_record_count": len(report.geo_preflight_records),
        "fx_rate_records": _model_to_jsonable(report.fx_rate_records),
        "study_design": _model_to_jsonable(report.study_design),
        "regulatory_context_record_count": len(report.regulatory_context_records),
        "due_diligence_item_count": len(report.due_diligence_checklist),
    }


def _capture_audit_payload(
    capture: CaptureResult,
    *,
    clean_evidence: bool,
) -> dict[str, Any]:
    return {
        "capture_id": capture.capture_id,
        "experiment_id": capture.experiment_id,
        "country": capture.country,
        "target_region": capture.target_region,
        "target_postal_code": capture.target_postal_code,
        "audit_group_key": capture.audit_group_key,
        "sample_index": capture.sample_index,
        "status": _enum_value(capture.status),
        "trace_id": capture.trace_id,
        "response_time_ms": capture.response_time_ms,
        "http_status_code": capture.http_status_code,
        "dispatch_jitter_ms": capture.dispatch_jitter_ms,
        "html_path": str(capture.html_path),
        "html_sha256": capture.html_sha256,
        "screenshot_path": str(capture.screenshot_path),
        "screenshot_sha256": capture.screenshot_sha256,
        "target_block_screenshot_path": (
            str(capture.target_block_screenshot_path)
            if capture.target_block_screenshot_path
            else None
        ),
        "target_block_screenshot_sha256": capture.target_block_screenshot_sha256,
        "dom_composite_hash": capture.dom_subtree_hashes.composite,
        "content_hash": capture.content_hash,
        "clean_evidence": clean_evidence,
        "capture_attempts": _model_to_jsonable(capture.capture_attempts),
    }


class EvidenceManager(EvidenceStore):
    """Primary storage boundary name used by business-flow workers."""


# ---------------------------------------------------------------------------
# Backward-compatible functional API
# ---------------------------------------------------------------------------


def persist_capture(capture: RawCapture | CaptureResult, artifacts_root: Path) -> Path:
    """Persist capture evidence and return the raw HTML path.

    Existing coordinator code passes RawCapture. New code may pass CaptureResult
    to persist its JSON sidecar after artifact verification.
    """

    store = EvidenceStore(artifacts_root)
    if isinstance(capture, CaptureResult):
        store.persist_capture_result(capture)
        return capture.html_path

    store.persist_raw_capture(capture)
    if capture.html_path is None:
        raise EvidenceIntegrityError(f"capture {capture.capture_id} did not persist HTML")
    return capture.html_path


def persist_extraction_result(
    extraction: ExtractionResult,
    artifacts_root: Path,
) -> Path:
    """Persist an ExtractionResult JSON artifact."""

    return EvidenceStore(artifacts_root).persist_extraction_result(extraction)


def persist_observation(
    observation: OfferObservation,
    artifacts_root: Path,
) -> Path:
    """Persist an OfferObservation JSON artifact."""

    return EvidenceStore(artifacts_root).persist_offer_observation(observation)


def persist_report(report: DisparityReport, artifacts_root: Path) -> Path:
    """Persist report JSON and set report.report_sha256."""

    return EvidenceStore(artifacts_root).persist_report(report)


def write_manifest(
    captures: Sequence[RawCapture | CaptureResult],
    observations: Sequence[OfferObservation | ExtractionResult],
    experiment_id: str,
    artifacts_root: Path,
    *,
        report: DisparityReport | None = None,
        geo_preflight_records: Sequence[GeoPreflightRecord | dict[str, Any]] | None = None,
        fx_rate_records: Sequence[FXRateRecord | dict[str, Any]] | None = None,
        study_design: StudyDesignMetadata | dict[str, Any] | None = None,
        regulatory_context_records: Sequence[RegulatoryContextRecord | dict[str, Any]] | None = None,
        due_diligence_checklist: Sequence[DueDiligenceChecklistItem | dict[str, Any]] | None = None,
) -> tuple[Path, str]:
    """Write evidence manifest JSON and return (path, sha256)."""

    return EvidenceStore(artifacts_root).write_manifest(
        captures,
        observations,
        experiment_id,
        report=report,
        geo_preflight_records=geo_preflight_records,
        fx_rate_records=fx_rate_records,
        study_design=study_design,
        regulatory_context_records=regulatory_context_records,
        due_diligence_checklist=due_diligence_checklist,
    )


def append_audit_event(
    event_type: str,
    payload: dict[str, Any],
    audit_log_path: Path,
) -> None:
    """Append a single JSONL event to the audit log without truncating it."""

    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "ts": _utc_now().isoformat(),
        **payload,
    }
    with audit_log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(_jsonl_line(event))
        fh.write("\n")


def append_capture_result(
    capture: CaptureResult,
    audit_log_path: Path,
    *,
    event_type: str = "capture_result_recorded",
) -> None:
    """Append a CaptureResult-specific JSONL audit event."""

    append_audit_event(
        event_type,
        _capture_audit_payload(
            capture,
            clean_evidence=_enum_value(capture.status) == CaptureStatus.SUCCESS.value,
        ),
        audit_log_path,
    )


def iter_audit_events(audit_log_path: Path) -> Iterable[dict[str, Any]]:
    """Yield parsed audit JSONL events in file order."""

    if not audit_log_path.exists():
        return
    with audit_log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                yield json.loads(stripped)
