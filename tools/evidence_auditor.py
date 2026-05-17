"""Evidence manifest SHA-256 auditor.

This tool re-hashes persisted HTML and screenshot artifacts and compares them
with manifest records. It is a diagnostic guardrail for append-only evidence
storage changes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AuditResult:
    """One artifact verification result."""

    capture_id: str
    artifact_kind: str
    path: Path
    expected_sha256: str | None
    actual_sha256: str | None
    ok: bool
    note: str = ""


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""

    parser = argparse.ArgumentParser(description="Reconcile evidence artifact hashes.")
    parser.add_argument(
        "--manifest",
        required=True,
        help="Path to manifest.json or evidence_manifest.json.",
    )
    return parser.parse_args()


def sha256_path(path: Path) -> str:
    """Compute SHA-256 for a file."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_artifact_path(
    manifest_dir: Path,
    capture_id: str,
    manifest_value: str | None,
    suffix: str,
) -> Path:
    """Resolve an artifact path from manifest value or same-directory fallback."""

    if manifest_value:
        candidate = Path(manifest_value)
        if candidate.exists():
            return candidate
        if not candidate.is_absolute():
            relative_candidate = manifest_dir / candidate
            if relative_candidate.exists():
                return relative_candidate

    same_dir = manifest_dir / f"{capture_id}{suffix}"
    if same_dir.exists():
        return same_dir

    matches = list(manifest_dir.rglob(f"{capture_id}{suffix}"))
    if matches:
        return matches[0]

    return same_dir


def capture_records(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Return capture records from supported manifest layouts."""

    captures = manifest.get("captures")
    if isinstance(captures, list):
        return [record for record in captures if isinstance(record, dict)]

    records = manifest.get("records")
    if isinstance(records, list):
        return [record for record in records if isinstance(record, dict)]

    raise ValueError("manifest must contain a 'captures' or 'records' list")


def audit_manifest(manifest_path: Path) -> list[AuditResult]:
    """Audit all capture artifacts referenced by a manifest."""

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_dir = manifest_path.parent
    results: list[AuditResult] = []

    for record in capture_records(manifest):
        capture_id = str(record.get("capture_id") or "")
        if not capture_id:
            results.append(
                AuditResult(
                    capture_id="<missing>",
                    artifact_kind="record",
                    path=manifest_path,
                    expected_sha256=None,
                    actual_sha256=None,
                    ok=False,
                    note="capture_id missing",
                )
            )
            continue

        artifact_specs = [
            ("html", ".html", record.get("html_path"), record.get("html_sha256")),
            (
                "screenshot",
                ".png",
                record.get("screenshot_path"),
                record.get("screenshot_sha256"),
            ),
        ]
        for kind, suffix, path_value, expected in artifact_specs:
            path = resolve_artifact_path(
                manifest_dir,
                capture_id,
                str(path_value) if path_value else None,
                suffix,
            )
            if not path.exists():
                results.append(
                    AuditResult(
                        capture_id=capture_id,
                        artifact_kind=kind,
                        path=path,
                        expected_sha256=str(expected) if expected else None,
                        actual_sha256=None,
                        ok=False,
                        note="artifact file not found",
                    )
                )
                continue

            actual = sha256_path(path)
            expected_text = str(expected).lower() if expected else None
            results.append(
                AuditResult(
                    capture_id=capture_id,
                    artifact_kind=kind,
                    path=path,
                    expected_sha256=expected_text,
                    actual_sha256=actual,
                    ok=actual == expected_text,
                    note="" if actual == expected_text else "sha256 mismatch",
                )
            )
    return results


def print_results(results: list[AuditResult]) -> None:
    """Print an audit checklist and assert all results pass."""

    failures = 0
    for result in results:
        status = "PASS" if result.ok else "FAIL"
        print(
            f"[{status}] capture={result.capture_id} kind={result.artifact_kind} "
            f"path={result.path}"
        )
        if not result.ok:
            failures += 1
            print(f"       expected={result.expected_sha256}")
            print(f"       actual={result.actual_sha256}")
            print(f"       note={result.note}")

    assert failures == 0, f"evidence audit failed for {failures} artifact(s)"
    print(f"Evidence audit passed: {len(results)} artifact checks verified.")


def main() -> None:
    """Run manifest evidence reconciliation."""

    args = parse_args()
    manifest_path = Path(args.manifest).expanduser().resolve()
    if not manifest_path.exists():
        raise SystemExit(f"manifest not found: {manifest_path}")

    try:
        print_results(audit_manifest(manifest_path))
    except AssertionError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
