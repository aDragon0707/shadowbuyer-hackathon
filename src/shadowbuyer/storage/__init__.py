"""Storage side-effect boundary exports."""

from shadowbuyer.storage.evidence import (
    EvidenceIntegrityError,
    EvidenceStore,
    append_audit_event,
    iter_audit_events,
    persist_capture,
    persist_extraction_result,
    persist_observation,
    persist_report,
    sha256_bytes,
    sha256_path,
    write_manifest,
)

__all__ = [
    "EvidenceIntegrityError",
    "EvidenceStore",
    "append_audit_event",
    "iter_audit_events",
    "persist_capture",
    "persist_extraction_result",
    "persist_observation",
    "persist_report",
    "sha256_bytes",
    "sha256_path",
    "write_manifest",
]
