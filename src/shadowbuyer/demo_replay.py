"""Offline replay summary for hackathon demos.

This module reads stored ShadowBuyer manifest/report JSON artifacts and prints
the parts judges need to understand without Bright Data credentials.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


DEFAULT_MANIFEST = Path(
    "examples/evidence_manifest_20260427T103325962668Z_65435faf.json"
)
DEFAULT_REPORT = Path(
    "examples/report_b74b58ec-cdc4-446e-a4e9-800ea7b46e14_20260427T103326417693Z.json"
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Replay a stored ShadowBuyer audit summary without live capture.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="Evidence manifest JSON path.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT,
        help="Report JSON path.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON instead of a text summary.",
    )
    return parser


def replay_summary(manifest_path: Path, report_path: Path) -> dict[str, Any]:
    manifest = _read_json(manifest_path)
    report = _read_json(report_path)

    captures = manifest.get("captures", [])
    observations = manifest.get("observations", [])
    capture_statuses = Counter(str(capture.get("status")) for capture in captures)
    countries = sorted({str(capture.get("country")) for capture in captures})

    clean_captures = [
        capture for capture in captures if capture.get("clean_evidence") is True
    ]
    target_crops = [
        capture
        for capture in clean_captures
        if capture.get("target_block_screenshot_sha256")
    ]

    displayed_by_country: dict[str, list[float]] = defaultdict(list)
    gross_by_country: dict[str, list[float]] = defaultdict(list)
    base_by_country: dict[str, list[float]] = defaultdict(list)
    tax_fee_statuses: dict[str, Counter[str]] = defaultdict(Counter)
    cancellation_by_country: dict[str, Counter[str]] = defaultdict(Counter)
    breakfast_by_country: dict[str, Counter[str]] = defaultdict(Counter)
    promotion_by_country: dict[str, Counter[str]] = defaultdict(Counter)
    price_basis_by_country: dict[str, Counter[str]] = defaultdict(Counter)
    target_statuses = Counter()
    for observation in observations:
        country = str(observation.get("country") or observation.get("proxy_country"))
        displayed = observation.get("normalized_usd_price")
        gross = observation.get("gross_price_usd_estimate")
        base = observation.get("base_price_usd_estimate")
        if isinstance(displayed, (int, float)):
            displayed_by_country[country].append(float(displayed))
        if isinstance(gross, (int, float)):
            gross_by_country[country].append(float(gross))
        if isinstance(base, (int, float)):
            base_by_country[country].append(float(base))
        if observation.get("offer_block_match_status"):
            target_statuses[str(observation["offer_block_match_status"])] += 1
        tax_fee_statuses[country][_tax_fee_status(observation)] += 1
        cancellation = _clean_label(observation.get("cancellation_policy"))
        if cancellation:
            cancellation_by_country[country][cancellation] += 1
        breakfast_by_country[country][str(observation.get("breakfast_included"))] += 1
        promotion = _clean_label(observation.get("promotion_label")) or "none"
        promotion_by_country[country][promotion] += 1
        price_basis = _clean_label(observation.get("price_basis")) or "unknown"
        price_basis_by_country[country][price_basis] += 1

    return {
        "experiment_id": manifest.get("experiment_id") or report.get("experiment_id"),
        "countries": countries,
        "captures": {
            "total": len(captures),
            "clean": len(clean_captures),
            "failed_or_unverified": len(captures) - len(clean_captures),
            "statuses": dict(sorted(capture_statuses.items())),
            "target_block_crops": len(target_crops),
        },
        "observations": {
            "total": len(observations),
            "target_offer_statuses": dict(sorted(target_statuses.items())),
        },
        "displayed_price_usd": _price_summary(displayed_by_country),
        "gross_price_usd_estimate": _price_summary(gross_by_country),
        "base_price_usd_estimate": _price_summary(base_by_country),
        "booking_signal_lenses": {
            "tax_fee_statuses": _counter_table(tax_fee_statuses),
            "cancellation_policy": _counter_table(cancellation_by_country),
            "breakfast_included": _counter_table(breakfast_by_country),
            "promotion_label": _counter_table(promotion_by_country),
            "price_basis": _counter_table(price_basis_by_country),
        },
        "report": {
            "labels": report.get("labels", []),
            "primary_p_value": report.get("primary_p_value"),
            "is_significant": report.get("is_significant"),
            "repeated_sampling_used": report.get("repeated_sampling_used"),
            "fingerprint_controlled": report.get("fingerprint_controlled"),
            "jitter_disclosed": report.get("jitter_disclosed"),
            "condition_equivalence": report.get("condition_equivalence"),
        },
        "integrity": {
            "manifest_path": str(manifest_path),
            "manifest_sha256": report.get("evidence_manifest_sha256"),
            "report_path": str(report_path),
            "report_sha256": report.get("report_sha256"),
        },
        "claim_boundary": (
            "Bounded consumer-facing transparency audit; not a legal "
            "discrimination or platform-wide conclusion."
        ),
    }


def format_summary(summary: dict[str, Any]) -> str:
    captures = summary["captures"]
    report = summary["report"]
    lines = [
        "ShadowBuyer Offline Replay",
        "==========================",
        f"Experiment: {summary['experiment_id']}",
        f"Countries: {', '.join(summary['countries'])}",
        "",
        "Evidence",
        "--------",
        (
            f"Captures: {captures['clean']}/{captures['total']} clean, "
            f"{captures['failed_or_unverified']} failed or unverified"
        ),
        f"Statuses: {captures['statuses']}",
        f"Target-block visual crops: {captures['target_block_crops']}",
        f"Observations: {summary['observations']['total']}",
        f"Target offer statuses: {summary['observations']['target_offer_statuses']}",
        "",
        "Displayed Price Lens",
        "--------------------",
        *_format_price_rows(summary["displayed_price_usd"]),
        "",
        "Gross Estimate Lens",
        "-------------------",
        *_format_price_rows(summary["gross_price_usd_estimate"]),
        "",
        "Base Estimate Lens",
        "------------------",
        *_format_price_rows(summary["base_price_usd_estimate"]),
        "",
        "Booking Signal Lenses",
        "----------------------",
        *_format_signal_rows(summary["booking_signal_lenses"]),
        "",
        "Review",
        "------",
        f"Labels: {report['labels']}",
        f"Primary p-value: {report['primary_p_value']}",
        f"Significant: {report['is_significant']}",
        f"Repeated sampling: {report['repeated_sampling_used']}",
        f"Fingerprint controlled: {report['fingerprint_controlled']}",
        f"Jitter disclosed: {report['jitter_disclosed']}",
        "",
        "Boundary",
        "--------",
        summary["claim_boundary"],
    ]

    condition = report.get("condition_equivalence") or {}
    if condition.get("evaluated"):
        lines.extend(
            [
                "",
                "Condition Gate",
                "--------------",
                f"Equivalent: {condition.get('equivalent')}",
                f"Blocking fields: {condition.get('blocking_fields')}",
            ]
        )

    return "\n".join(lines)


def _price_summary(values_by_country: dict[str, list[float]]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for country, values in sorted(values_by_country.items()):
        rows[country] = {
            "n": len(values),
            "mean": round(mean(values), 4) if values else None,
            "values": values,
        }
    return rows


def _counter_table(counters: dict[str, Counter[str]]) -> dict[str, dict[str, int]]:
    return {
        country: dict(sorted(counter.items()))
        for country, counter in sorted(counters.items())
    }


def _format_signal_rows(lenses: dict[str, dict[str, dict[str, int]]]) -> list[str]:
    rows: list[str] = []
    for lens, by_country in lenses.items():
        rows.append(f"{lens}:")
        if not by_country:
            rows.append("  No values available.")
            continue
        for country, counts in by_country.items():
            rows.append(f"  {country}: {counts}")
    return rows


def _tax_fee_status(observation: dict[str, Any]) -> str:
    if observation.get("taxes_included") is True:
        return "included"
    texts = " ".join(str(value).lower() for value in observation.get("taxes_fees_texts") or [])
    if "excluded" in texts or "not included" in texts:
        return "excluded_or_not_included"
    if texts:
        return "visible_tax_fee_text"
    return "unknown"


def _clean_label(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def _format_price_rows(rows: dict[str, dict[str, Any]]) -> list[str]:
    if not rows:
        return ["No values available."]
    return [
        f"{country}: n={row['n']} mean={row['mean']} values={row['values']}"
        for country, row in rows.items()
    ]


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    args = build_parser().parse_args()
    summary = replay_summary(args.manifest, args.report)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(format_summary(summary))


if __name__ == "__main__":
    main()
