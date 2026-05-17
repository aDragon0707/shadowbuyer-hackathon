"""Generate a read-only due-diligence Markdown report for one experiment.

The script reads completed run artifacts, verifies hashes, and writes a derived
summary artifact. It never reruns capture and never mutates evidence files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))


DEFAULT_ARTIFACTS_ROOT = Path("F:/booking/artifacts")


def build_due_diligence_report(
    experiment_id: str,
    *,
    artifacts_root: Path = DEFAULT_ARTIFACTS_ROOT,
) -> dict[str, Any]:
    """Return due-diligence verification data for a completed experiment."""

    run_dir = artifacts_root / "runs" / experiment_id
    if not run_dir.exists():
        raise FileNotFoundError(f"missing run directory: {run_dir}")

    manifest_path = _latest_file(run_dir, "evidence_manifest_*.json")
    report_path = _latest_file(run_dir, "report_*.json", required=False)
    manifest = _load_json(manifest_path)
    report = _load_json(report_path) if report_path else {}

    geo = _verify_geo_preflight(manifest)
    evidence = _verify_evidence_chain(manifest)
    visual_qa = _verify_visual_qa(manifest)
    condition_equivalence = _condition_equivalence(report)
    manifest_sha = _verify_sidecar_sha(manifest_path)
    report_sha = _verify_sidecar_sha(report_path) if report_path else None

    return {
        "schema_version": "due-diligence-report-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "experiment_id": experiment_id,
        "run_dir": str(run_dir),
        "manifest_path": str(manifest_path),
        "manifest_sha256_actual": _sha256_path(manifest_path),
        "manifest_sha256_sidecar_ok": manifest_sha,
        "report_path": str(report_path) if report_path else None,
        "report_sha256_sidecar_ok": report_sha,
        "geo_preflight": geo,
        "evidence_chain": evidence,
        "target_offer_block_visual_qa": visual_qa,
        "condition_equivalence": condition_equivalence,
        "claim_boundary": (
            "This is an external-review readiness artifact. It verifies "
            "provenance and methodology metadata, but does not create a legal, "
            "investment, or platform-wide conclusion."
        ),
    }


def write_due_diligence_markdown(
    experiment_id: str,
    *,
    artifacts_root: Path = DEFAULT_ARTIFACTS_ROOT,
    output_dir: Path | None = None,
) -> Path:
    """Write a Markdown due-diligence report plus a SHA-256 sidecar."""

    payload = build_due_diligence_report(
        experiment_id,
        artifacts_root=artifacts_root,
    )
    destination = output_dir or Path(payload["run_dir"])
    destination.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = destination / f"due_diligence_{experiment_id}_{stamp}.md"
    written = _write_text_once(path, render_due_diligence_markdown(payload))
    _write_text_once(written.with_suffix(written.suffix + ".sha256"), _sha256_path(written))
    return written


def render_due_diligence_markdown(payload: dict[str, Any]) -> str:
    """Render a committee/client-facing Markdown summary."""

    geo = payload["geo_preflight"]
    evidence = payload["evidence_chain"]
    visual = payload["target_offer_block_visual_qa"]
    condition = payload["condition_equivalence"]
    lines = [
        "# Due-Diligence Readiness Report",
        "",
        f"**Experiment ID:** `{payload['experiment_id']}`",
        f"**Generated:** {payload['generated_at']}",
        f"**Manifest:** `{payload['manifest_path']}`",
        f"**Report:** `{payload['report_path']}`",
        "",
        "## Verification Summary",
        "",
        "| Check | Status | Detail |",
        "|---|---|---|",
        _row(
            "Proxy geo-contamination",
            geo["passed"],
            f"{geo['passed_count']}/{geo['record_count']} preflight record(s) passed",
        ),
        _row(
            "HTML hash validity",
            evidence["html_ok_count"] == evidence["capture_count"],
            f"{evidence['html_ok_count']}/{evidence['capture_count']} HTML artifact(s)",
        ),
        _row(
            "Screenshot hash validity",
            evidence["screenshot_ok_count"] == evidence["capture_count"],
            (
                f"{evidence['screenshot_ok_count']}/"
                f"{evidence['capture_count']} screenshot artifact(s)"
            ),
        ),
        _row(
            "Price integrity hash",
            evidence["price_integrity_ok_count"] == evidence["observation_count"],
            (
                f"{evidence['price_integrity_ok_count']}/"
                f"{evidence['observation_count']} observation(s)"
            ),
        ),
        _row(
            "Target offer block crops",
            visual["crop_exists_count"] == visual["expected_crop_count"],
            (
                f"{visual['crop_exists_count']}/"
                f"{visual['expected_crop_count']} expected crop artifact(s)"
            ),
        ),
        _row(
            "Condition equivalence",
            condition["equivalent"],
            condition["status"],
        ),
        "",
        "## Condition Equivalence",
        "",
        f"Evaluated: `{condition['evaluated']}`",
        f"Equivalent: `{condition['equivalent']}`",
        f"Blocking fields: `{', '.join(condition['blocking_fields']) or 'none'}`",
        "",
        "## Integrity Notes",
        "",
        f"- Manifest SHA-256 sidecar ok: `{payload['manifest_sha256_sidecar_ok']}`",
        f"- Report SHA-256 sidecar ok: `{payload['report_sha256_sidecar_ok']}`",
        f"- Evidence mismatches: `{', '.join(evidence['mismatches']) or 'none'}`",
        f"- Visual QA missing crops: `{', '.join(visual['missing_crops']) or 'none'}`",
        "",
        f"Claim boundary: {payload['claim_boundary']}",
        "",
    ]
    return "\n".join(lines)


def _verify_geo_preflight(manifest: dict[str, Any]) -> dict[str, Any]:
    records = list(manifest.get("geo_preflight_records") or [])
    passed = [
        record
        for record in records
        if record.get("passed") is True
        and str(record.get("expected_country") or "").upper()
        == str(record.get("observed_country") or "").upper()
    ]
    return {
        "record_count": len(records),
        "passed_count": len(passed),
        "passed": bool(records) and len(passed) == len(records),
        "records": records,
    }


def _verify_evidence_chain(manifest: dict[str, Any]) -> dict[str, Any]:
    captures = list(manifest.get("captures") or [])
    observations = list(manifest.get("observations") or [])
    html_ok = 0
    screenshot_ok = 0
    price_ok = 0
    mismatches: list[str] = []

    for capture in captures:
        capture_id = capture.get("capture_id", "<unknown>")
        if _artifact_hash_matches(capture.get("html_path"), capture.get("html_sha256")):
            html_ok += 1
        else:
            mismatches.append(f"{capture_id}:html")
        if _artifact_hash_matches(
            capture.get("screenshot_path"),
            capture.get("screenshot_sha256"),
        ):
            screenshot_ok += 1
        else:
            mismatches.append(f"{capture_id}:screenshot")

    for observation in observations:
        price_integrity = observation.get("price_integrity") or {}
        hash_inputs = price_integrity.get("hash_inputs")
        expected = price_integrity.get("price_integrity_hash")
        if (
            isinstance(hash_inputs, dict)
            and expected
            and _sha256_json(hash_inputs) == str(expected).lower()
        ):
            price_ok += 1
        else:
            record_id = (
                observation.get("extraction_id")
                or observation.get("observation_id")
                or "<unknown>"
            )
            mismatches.append(f"{record_id}:price_integrity")

    return {
        "capture_count": len(captures),
        "observation_count": len(observations),
        "html_ok_count": html_ok,
        "screenshot_ok_count": screenshot_ok,
        "price_integrity_ok_count": price_ok,
        "mismatches": mismatches,
    }


def _verify_visual_qa(manifest: dict[str, Any]) -> dict[str, Any]:
    captures = list(manifest.get("captures") or [])
    expected = [
        capture
        for capture in captures
        if capture.get("clean_evidence")
        and (
            capture.get("target_block_screenshot_path")
            or capture.get("target_block_screenshot_sha256")
        )
    ]
    crop_ok = 0
    missing: list[str] = []
    for capture in expected:
        if _artifact_hash_matches(
            capture.get("target_block_screenshot_path"),
            capture.get("target_block_screenshot_sha256"),
        ):
            crop_ok += 1
        else:
            missing.append(str(capture.get("capture_id") or "<unknown>"))
    return {
        "expected_crop_count": len(expected),
        "crop_exists_count": crop_ok,
        "missing_crops": missing,
    }


def _condition_equivalence(report: dict[str, Any]) -> dict[str, Any]:
    condition = report.get("condition_equivalence") or {}
    evaluated = bool(condition.get("evaluated", False))
    equivalent = bool(condition.get("equivalent", False))
    blocking = list(condition.get("blocking_fields") or [])
    if not report:
        status = "missing report JSON"
    elif not evaluated:
        status = "not evaluated"
    elif equivalent:
        status = "equivalent"
    else:
        status = f"blocked on {', '.join(blocking)}"
    return {
        "evaluated": evaluated,
        "equivalent": equivalent,
        "blocking_fields": blocking,
        "status": status,
        "checks": list(condition.get("checks") or []),
    }


def _row(name: str, ok: bool, detail: str) -> str:
    status = "PASS" if ok else "REVIEW"
    return f"| {name} | `{status}` | {detail} |"


def _latest_file(
    directory: Path,
    pattern: str,
    *,
    required: bool = True,
) -> Path | None:
    matches = sorted(directory.glob(pattern), key=lambda path: path.stat().st_mtime)
    if matches:
        return matches[-1]
    if required:
        raise FileNotFoundError(f"missing {pattern} under {directory}")
    return None


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_sidecar_sha(path: Path | None) -> bool | None:
    if path is None:
        return None
    sidecar = path.with_suffix(path.suffix + ".sha256")
    if not sidecar.exists():
        return None
    return sidecar.read_text(encoding="ascii").strip().lower() == _sha256_path(path)


def _artifact_hash_matches(path_value: Any, expected_sha256: Any) -> bool:
    if not path_value or not expected_sha256:
        return False
    path = Path(str(path_value))
    if not path.exists() or not path.is_file():
        return False
    return _sha256_path(path) == str(expected_sha256).lower()


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_json(payload: dict[str, Any]) -> str:
    data = json.dumps(
        payload,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _write_text_once(path: Path, text: str) -> Path:
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        if existing == text:
            return path
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        path = path.with_name(f"{path.stem}_{digest}{path.suffix}")
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a due-diligence Markdown report for one experiment.",
    )
    parser.add_argument("experiment_id", help="Completed experiment id.")
    parser.add_argument(
        "--artifacts-root",
        type=Path,
        default=DEFAULT_ARTIFACTS_ROOT,
        help="Artifact root containing runs/<experiment_id>.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output directory for the derived Markdown artifact.",
    )
    args = parser.parse_args()
    path = write_due_diligence_markdown(
        args.experiment_id,
        artifacts_root=args.artifacts_root,
        output_dir=args.output_dir,
    )
    print(json.dumps({"markdown_path": str(path)}, indent=2))


if __name__ == "__main__":
    main()
