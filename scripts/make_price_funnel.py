"""Build price-funnel analysis artifacts from stored extraction JSON files.

This script is intentionally offline: it reads completed evidence artifacts and
does not rerun live capture or mutate evidence files. It creates derived
analysis artifacts for committee memos and policy decks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from shadowbuyer.agents.extraction_reviewer import (  # noqa: E402
    _extract_base_price_estimate,
    _extract_included_tax_fee_adjustment,
)


def build_price_funnel(run_dir: Path) -> dict[str, Any]:
    """Return display/gross/base funnel arrays by country."""

    extraction_dir = run_dir / "extractions"
    if not extraction_dir.exists():
        raise FileNotFoundError(f"missing extraction directory: {extraction_dir}")

    countries: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "displayed_usd": [],
            "gross_estimate_usd": [],
            "included_mandatory_fees_usd": [],
            "base_rate_usd": [],
            "base_rate_null_count": 0,
            "base_rate_notes": Counter(),
        }
    )
    extraction_count = 0

    for path in sorted(extraction_dir.glob("*.extraction_result.json")):
        extraction_count += 1
        extraction = _load_extraction(path)
        country = str(extraction.get("proxy_country") or "").upper()
        if not country:
            country = "UNKNOWN"

        displayed = extraction.get("normalized_usd_price")
        gross = extraction.get("gross_price_usd_estimate")
        included_usd, base_usd, base_note = _base_fields(extraction)

        row = countries[country]
        row["displayed_usd"].append(displayed)
        row["gross_estimate_usd"].append(gross)
        row["included_mandatory_fees_usd"].append(included_usd)
        row["base_rate_usd"].append(base_usd)
        if base_usd is None:
            row["base_rate_null_count"] += 1
        row["base_rate_notes"][base_note] += 1

    rendered_countries: dict[str, dict[str, Any]] = {}
    for country, row in sorted(countries.items()):
        rendered_countries[country] = {
            "displayed_usd": row["displayed_usd"],
            "gross_estimate_usd": row["gross_estimate_usd"],
            "included_mandatory_fees_usd": row["included_mandatory_fees_usd"],
            "base_rate_usd": row["base_rate_usd"],
            "base_rate_null_count": row["base_rate_null_count"],
            "base_rate_notes": dict(sorted(row["base_rate_notes"].items())),
            "summary": {
                "displayed_usd": _series_summary(row["displayed_usd"]),
                "gross_estimate_usd": _series_summary(row["gross_estimate_usd"]),
                "included_mandatory_fees_usd": _series_summary(
                    row["included_mandatory_fees_usd"]
                ),
                "base_rate_usd": _series_summary(row["base_rate_usd"]),
            },
        }

    return {
        "schema_version": "price-funnel-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_run_dir": str(run_dir),
        "extraction_count": extraction_count,
        "countries": rendered_countries,
        "claim_boundary": (
            "Derived analysis artifact. Base-rate values remain null when "
            "visible evidence does not support tax/fee stripping. This is not "
            "a legal or investment conclusion."
        ),
    }


def write_price_funnel_artifacts(
    run_dir: Path,
    *,
    output_dir: Path | None = None,
    stem: str = "price_funnel",
) -> tuple[Path, Path]:
    """Write JSON/Markdown funnel artifacts plus .sha256 sidecars."""

    output = output_dir or run_dir
    output.mkdir(parents=True, exist_ok=True)
    payload = build_price_funnel(run_dir)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    json_path = output / f"{stem}_{stamp}.json"
    md_path = output / f"{stem}_{stamp}.md"

    _write_text_once(json_path, json.dumps(payload, indent=2, sort_keys=True))
    _write_text_once(md_path, render_price_funnel_markdown(payload))
    _write_sha_sidecar(json_path)
    _write_sha_sidecar(md_path)
    return json_path, md_path


def render_price_funnel_markdown(payload: dict[str, Any]) -> str:
    """Render a committee-friendly Markdown price funnel."""

    lines = [
        "# Price Funnel - Transparency Asymmetry",
        "",
        f"**Generated:** {payload['generated_at']}",
        f"**Source run:** `{payload['source_run_dir']}`",
        "",
        "This is a derived analysis artifact. It does not mutate evidence files.",
        "",
        "| Country | Base-rate USD | Displayed USD | Gross-estimate USD | Finding |",
        "|---|---:|---:|---:|---|",
    ]
    for country, row in payload["countries"].items():
        base = _summary_cell(row["summary"]["base_rate_usd"])
        displayed = _summary_cell(row["summary"]["displayed_usd"])
        gross = _summary_cell(row["summary"]["gross_estimate_usd"])
        finding = _finding(row)
        lines.append(f"| {country} | {base} | {displayed} | {gross} | {finding} |")

    lines.extend(
        [
            "",
            "```mermaid",
            "flowchart LR",
        ]
    )
    for country, row in payload["countries"].items():
        prefix = _node_prefix(country)
        base = _summary_label(row["summary"]["base_rate_usd"])
        displayed = _summary_label(row["summary"]["displayed_usd"])
        gross = _summary_label(row["summary"]["gross_estimate_usd"])
        lines.append(f'  {prefix}0["{country} base-rate\\n{base}"] --> {prefix}1["{country} displayed\\n{displayed}"]')
        lines.append(f'  {prefix}1 --> {prefix}2["{country} gross-estimate\\n{gross}"]')
    lines.extend(
        [
            "```",
            "",
            f"Claim boundary: {payload['claim_boundary']}",
            "",
        ]
    )
    return "\n".join(lines)


def _load_extraction(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    extraction = payload.get("extraction", payload)
    if not isinstance(extraction, dict):
        raise ValueError(f"invalid extraction payload in {path}")
    return extraction


def _base_fields(extraction: dict[str, Any]) -> tuple[float | None, float | None, str | None]:
    included_usd = extraction.get("included_mandatory_fees_usd")
    base_usd = extraction.get("base_price_usd_estimate")
    base_note = extraction.get("base_price_adjustment_note")
    if "base_price_usd_estimate" in extraction:
        return included_usd, base_usd, base_note

    text = str(extraction.get("offer_block_text") or "")
    taxes_fees_texts = list(extraction.get("taxes_fees_texts") or [])
    texts = {
        "price_block": text,
        "taxes_fees_block": " ".join(str(value) for value in taxes_fees_texts),
    }
    included = _extract_included_tax_fee_adjustment(
        texts,
        text,
        taxes_fees_texts,
        extraction.get("raw_currency"),
        extraction.get("raw_price"),
    )
    base = _extract_base_price_estimate(
        texts,
        text,
        taxes_fees_texts,
        extraction.get("raw_currency"),
        extraction.get("raw_price"),
        extraction.get("taxes_included"),
        included.get("included_mandatory_fees_raw"),
        included.get("included_tax_fee_adjustment_note"),
    )
    return (
        included.get("included_mandatory_fees_usd"),
        base.get("base_price_usd_estimate"),
        base.get("base_price_adjustment_note"),
    )


def _series_summary(values: list[Any]) -> dict[str, Any]:
    numeric = [float(value) for value in values if isinstance(value, (int, float))]
    return {
        "n": len(values),
        "n_numeric": len(numeric),
        "n_null": len(values) - len(numeric),
        "unique_values": sorted(set(round(value, 2) for value in numeric)),
        "first_value": round(numeric[0], 2) if numeric else None,
    }


def _summary_cell(summary: dict[str, Any]) -> str:
    if summary["n_numeric"] == 0:
        return f"`null x{summary['n_null']}`"
    if len(summary["unique_values"]) == 1 and summary["n_null"] == 0:
        return f"`{summary['unique_values'][0]:.2f} x{summary['n_numeric']}`"
    return (
        f"`numeric={summary['n_numeric']}, null={summary['n_null']}, "
        f"unique={summary['unique_values']}`"
    )


def _summary_label(summary: dict[str, Any]) -> str:
    if summary["n_numeric"] == 0:
        return f"null x{summary['n_null']}"
    if len(summary["unique_values"]) == 1 and summary["n_null"] == 0:
        return f"{summary['unique_values'][0]:.2f} x{summary['n_numeric']}"
    return f"numeric {summary['n_numeric']}, null {summary['n_null']}"


def _finding(row: dict[str, Any]) -> str:
    base = row["summary"]["base_rate_usd"]
    displayed = row["summary"]["displayed_usd"]
    gross = row["summary"]["gross_estimate_usd"]
    if base["n_numeric"] == 0:
        return "base-rate not computable from visible evidence"
    if displayed["first_value"] == gross["first_value"]:
        return "displayed and gross are flat"
    return "displayed-to-gross increase"


def _node_prefix(country: str) -> str:
    return "".join(ch for ch in country.upper() if ch.isalnum()) or "COUNTRY"


def _write_text_once(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_sha_sidecar(path: Path) -> None:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(path.suffix + ".sha256").write_text(
        digest,
        encoding="ascii",
        newline="\n",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build price funnel artifacts.")
    parser.add_argument("run_dir", type=Path, help="Completed run directory.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for derived artifacts. Defaults to run_dir.",
    )
    args = parser.parse_args()
    json_path, md_path = write_price_funnel_artifacts(
        args.run_dir,
        output_dir=args.output_dir,
    )
    print(json.dumps({"json_path": str(json_path), "markdown_path": str(md_path)}, indent=2))


if __name__ == "__main__":
    main()

