"""Build hotel reply data cards from completed evidence artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNS_ROOT = PROJECT_ROOT / "artifacts" / "runs"
OUTPUT_DIR = PROJECT_ROOT / "03_Commercialization" / "Evidence_Briefs"
MD_OUTPUT = OUTPUT_DIR / "Hotel_Reply_Data_Cards_20260430.md"
JSON_OUTPUT = OUTPUT_DIR / "Hotel_Reply_Data_Cards_20260430.json"


@dataclass(frozen=True)
class CardTarget:
    slug: str
    hotel: str
    market: str
    booking_url: str
    official_direct_url: str | None
    target_room_title: str
    existing_experiment_id: str | None = None


TARGETS: list[CardTarget] = [
    CardTarget(
        "capella-singapore",
        "Capella Singapore",
        "SG",
        "https://www.booking.com/hotel/sg/capella-singapore.en-gb.html?checkin=2026-06-15&checkout=2026-06-17&group_adults=2&group_children=0&no_rooms=1",
        "https://capellahotels.com/en/capella-singapore",
        "One-Bedroom Villa with Private Pool",
        "capella-diagnostic-smoke-20260428T125503Z",
    ),
    CardTarget("upper-house", "The Upper House", "HK", "https://www.booking.com/hotel/hk/the-upper-house.html", "https://www.upperhouse.com/en/contact-us/", "Studio 70"),
    CardTarget("the-murray", "The Murray, Hong Kong, a Niccolo Hotel", "HK", "https://www.booking.com/hotel/hk/the-murray-hong-kong-a-niccolo.html", "https://www.niccolohotels.com/en/the-murray-hong-kong/contact-us", "N1 Deluxe"),
    CardTarget("singapore-edition", "The Singapore EDITION", "SG", "https://www.booking.com/hotel/sg/the-singapore-edition.html", "https://www.editionhotels.com/singapore/", "Guest Room"),
    CardTarget("mandarin-oriental-singapore", "Mandarin Oriental, Singapore", "SG", "https://www.booking.com/hotel/sg/mandarin-oriental-singapore.html", "https://www.mandarinoriental.com/en/singapore/marina-bay/contact-us", "Deluxe Room"),
    CardTarget("raffles-singapore", "Raffles Singapore", "SG", "https://www.booking.com/hotel/sg/raffles.html", "https://www.raffles.com/singapore/contact/", "State Room Suite"),
    CardTarget("fullerton-singapore", "The Fullerton Hotel Singapore", "SG", "https://www.booking.com/hotel/sg/the-fullerton-singapore.html", "https://www.fullertonhotels.com/fullerton-hotel-singapore/contact-us", "Heritage Room"),
    CardTarget("shangri-la-singapore", "Shangri-La Singapore", "SG", "https://www.booking.com/hotel/sg/shangri-la-hotel-singapore.html", "https://www.shangri-la.com/singapore/shangrila/about/contact-us/", "Tower Wing Deluxe"),
    CardTarget("st-regis-hong-kong", "The St. Regis Hong Kong", "HK", "https://www.booking.com/hotel/hk/the-st-regis-hong-kong.html", "https://www.marriott.com/en-us/hotels/hkgxr-the-st-regis-hong-kong/overview/", "Deluxe Room"),
    CardTarget("four-seasons-hong-kong", "Four Seasons Hotel Hong Kong", "HK", "https://www.booking.com/hotel/hk/four-seasons-hong-kong.html", "https://www.fourseasons.com/hongkong/contact_us/", "Deluxe Harbour View"),
    CardTarget("landmark-mandarin-hong-kong", "The Landmark Mandarin Oriental, Hong Kong", "HK", "https://www.booking.com/hotel/hk/the-landmark-mandarin-oriental.html", "https://www.mandarinoriental.com/en/hong-kong/the-landmark/contact-us", "L450 Superior"),
    CardTarget("mandarin-oriental-hong-kong", "Mandarin Oriental, Hong Kong", "HK", "https://www.booking.com/hotel/hk/mandarin-oriental.html", "https://www.mandarinoriental.com/en/hong-kong/victoria-harbour/contact-us", "City View"),
    CardTarget("four-seasons-singapore", "Four Seasons Hotel Singapore", "SG", "https://www.booking.com/hotel/sg/four-seasons-singapore.html", "https://www.fourseasons.com/singapore/contact_us/", "Deluxe Room"),
]


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def write_sha256_sidecar(path: Path) -> Path:
    sidecar = path.with_suffix(path.suffix + ".sha256")
    sidecar.write_text(sha256_path(path) + "\n", encoding="ascii", newline="\n")
    return sidecar


def latest_file(directory: Path, pattern: str) -> Path | None:
    matches = sorted(directory.glob(pattern), key=lambda path: path.stat().st_mtime)
    return matches[-1] if matches else None


def latest_run_for(target: CardTarget) -> Path | None:
    if target.existing_experiment_id:
        path = RUNS_ROOT / target.existing_experiment_id
        return path if path.exists() else None
    matches = sorted(RUNS_ROOT.glob(f"replycard-{target.slug}-20260430T*"))
    return matches[-1] if matches else None


def artifact_hash_ok(path_value: Any, expected_sha256: Any) -> bool:
    if not path_value or not expected_sha256:
        return False
    path = Path(str(path_value))
    return path.exists() and path.is_file() and sha256_path(path) == str(expected_sha256).lower()


def sidecar_ok(path: Path | None) -> bool | None:
    if path is None:
        return None
    sidecar = path.with_suffix(path.suffix + ".sha256")
    if not sidecar.exists():
        return None
    return sidecar.read_text(encoding="ascii").strip().lower() == sha256_path(path)


def load_run(run_dir: Path | None) -> tuple[Path | None, dict[str, Any], Path | None, dict[str, Any]]:
    if run_dir is None or not run_dir.exists():
        return None, {}, None, {}
    manifest_path = latest_file(run_dir, "evidence_manifest_*.json")
    report_path = latest_file(run_dir, "report_*.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path else {}
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path else {}
    return manifest_path, manifest, report_path, report


def verify_run(manifest: dict[str, Any]) -> dict[str, Any]:
    captures = list(manifest.get("captures") or [])
    observations = list(manifest.get("observations") or [])
    clean = sum(1 for capture in captures if capture.get("clean_evidence") is True)
    html_ok = sum(1 for capture in captures if artifact_hash_ok(capture.get("html_path"), capture.get("html_sha256")))
    shot_ok = sum(1 for capture in captures if artifact_hash_ok(capture.get("screenshot_path"), capture.get("screenshot_sha256")))
    crop_ok = sum(1 for capture in captures if artifact_hash_ok(capture.get("target_block_screenshot_path"), capture.get("target_block_screenshot_sha256")))
    price_ok = 0
    for obs in observations:
        integrity = obs.get("price_integrity") or {}
        if isinstance(integrity.get("hash_inputs"), dict) and integrity.get("price_integrity_hash"):
            if sha256_json(integrity["hash_inputs"]) == str(integrity["price_integrity_hash"]).lower():
                price_ok += 1
    return {
        "captures": len(captures),
        "observations": len(observations),
        "clean": clean,
        "dirty_or_unverified": len(captures) - clean,
        "html_hash_ok": html_ok,
        "screenshot_hash_ok": shot_ok,
        "target_crop_hash_ok": crop_ok,
        "price_integrity_ok": price_ok,
    }


def by_country(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in items:
        country = str(item.get("country") or item.get("proxy_country") or "").upper()
        if country:
            result[country] = item
    return result


def price_status_for_row(row: dict[str, Any], suspect_flat_100: bool) -> str:
    if row["clean"] != "yes":
        return "no_clean_capture"
    match_status = row.get("offer_block_match_status")
    if match_status and match_status != "matched":
        return str(match_status)
    if not isinstance(row.get("normalized_usd"), (int, float)):
        return "price_not_extracted"
    if suspect_flat_100:
        return "review_required_suspect_price_token"
    return "usable_x1_price_observation"


def annotate_price_status(rows: list[dict[str, Any]]) -> None:
    numeric_values = [
        float(row["normalized_usd"])
        for row in rows
        if row["clean"] == "yes" and isinstance(row.get("normalized_usd"), (int, float))
    ]
    suspect_flat_100 = (
        len(numeric_values) >= 2
        and all(abs(value - 100.0) < 0.01 for value in numeric_values)
        and all(
            row.get("taxes_fees_note") in (None, "", "null")
            for row in rows
            if row["clean"] == "yes"
        )
    )
    for row in rows:
        row["price_observation_status"] = price_status_for_row(row, suspect_flat_100)


def usable_price_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        row
        for row in rows
        if row.get("price_observation_status") == "usable_x1_price_observation"
    ]


def card_status(
    verify: dict[str, Any],
    rows: list[dict[str, Any]],
) -> str:
    if verify["captures"] == 0:
        return "blocked"
    if verify["clean"] == 0:
        return "blocked"
    if verify["clean"] == verify["captures"] and len(usable_price_rows(rows)) >= 3:
        return "complete"
    return "partial"


def clean_value(capture: dict[str, Any] | None) -> str:
    if not capture:
        return "not attempted"
    return "yes" if capture.get("clean_evidence") else "no"


def fmt(value: Any) -> str:
    if value is None or value == "":
        return "null"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value).replace("\n", " ")


def build_card(target: CardTarget) -> dict[str, Any]:
    run_dir = latest_run_for(target)
    manifest_path, manifest, report_path, report = load_run(run_dir)
    captures = list(manifest.get("captures") or [])
    observations = list(manifest.get("observations") or [])
    captures_by_country = by_country(captures)
    obs_by_country = by_country(observations)
    verify = verify_run(manifest)
    countries = ["SG", "US", "GB"]
    selected_room = None
    for obs in observations:
        selected_room = obs.get("matched_room_title") or obs.get("room_title") or obs.get("target_room_title")
        if selected_room:
            break
    selected_room = selected_room or target.target_room_title

    rows = []
    for country in countries:
        obs = obs_by_country.get(country)
        cap = captures_by_country.get(country)
        rows.append(
            {
                "country": country,
                "clean": clean_value(cap),
                "displayed_price": fmt(obs.get("price_raw_text") if obs else None),
                "normalized_usd": obs.get("normalized_usd_price") if obs else None,
                "gross_estimate": obs.get("gross_price_usd_estimate") if obs else None,
                "taxes_fees_note": "; ".join(obs.get("taxes_fees_texts") or []) if obs else "null",
                "cancellation": obs.get("cancellation_policy") if obs else None,
                "breakfast": obs.get("breakfast_included") if obs else None,
                "screenshot_path": str(cap.get("screenshot_path")) if cap else None,
                "target_crop_path": str(cap.get("target_block_screenshot_path")) if cap else None,
                "offer_block_match_status": obs.get("offer_block_match_status") if obs else None,
            }
        )

    annotate_price_status(rows)
    status = card_status(verify, rows)
    price_values = {
        row["country"]: row["normalized_usd"]
        for row in usable_price_rows(rows)
        if isinstance(row["normalized_usd"], (int, float))
    }
    tax_notes = {
        row["country"]: row["taxes_fees_note"]
        for row in rows
        if row["taxes_fees_note"] and row["taxes_fees_note"] != "null"
    }
    if len(price_values) >= 2 and len({round(value, 2) for value in price_values.values()}) > 1:
        one_line = "Initial x1 Booking.com diagnostic observed different displayed/FX-normalized prices across country views."
    elif len(price_values) >= 1:
        one_line = "Initial x1 Booking.com diagnostic captured usable Booking.com price observation(s), but does not support a stronger cross-country claim."
    elif len(tax_notes) >= 2:
        one_line = "Initial x1 Booking.com diagnostic observed country-view tax/fee presentation details for this property."
    elif verify["clean"] > 0:
        one_line = "Clean Booking.com HTML/screenshot evidence was captured, but target-room price extraction is partial or needs manual review."
    elif observations:
        one_line = "Initial x1 Booking.com diagnostic captured at least one hotel-specific Booking.com observation."
    else:
        one_line = "No clean Booking.com diagnostic observation is available yet."

    return {
        "hotel": target.hotel,
        "market": target.market,
        "booking_url": target.booking_url,
        "official_direct_url": target.official_direct_url,
        "dates": "2026-06-15 to 2026-06-17",
        "occupancy": "2 adults, 1 room",
        "selected_room_title": selected_room,
        "selected_offer_basis": "Booking.com x1 target-room diagnostic when matched; otherwise closest captured observation remains partial/null.",
        "status": status,
        "run_dir": str(run_dir) if run_dir else None,
        "booking_country_views_attempted": countries,
        "booking_rows": rows,
        "booking_price_observation_status_by_country": {
            row["country"]: row["price_observation_status"] for row in rows
        },
        "booking_manifest_path": str(manifest_path) if manifest_path else None,
        "booking_manifest_sha256_sidecar_ok": sidecar_ok(manifest_path),
        "booking_report_path": str(report_path) if report_path else None,
        "booking_report_sha256_sidecar_ok": sidecar_ok(report_path),
        "verification": verify,
        "report_labels": report.get("labels") or [],
        "primary_p_value": report.get("primary_p_value"),
        "condition_equivalence": report.get("condition_equivalence"),
        "direct_site_status": "direct_site_not_attempted_with_reason",
        "direct_site_room_title": None,
        "direct_site_displayed_price": None,
        "direct_site_taxes_fees_note": "Not captured in this P1 Booking.com evidence pass; direct-site booking engines require a separate per-chain workflow before any comparator claim.",
        "direct_site_screenshot_path": None,
        "one_line_sales_signal": one_line,
        "one_line_claim_boundary": "This is a single-observation x1 sales diagnostic, not a legal conclusion, not statistical evidence, and not a platform-wide finding.",
        "can_say": [
            "This is an initial x1 diagnostic view for the selected Booking.com property/date/occupancy.",
            "The run preserves raw HTML, rendered screenshot paths, hashes, manifest, and report artifacts when captures are clean.",
            "Any observed country-view differences need repeated sampling before stronger claims.",
        ],
        "cannot_say": [
            "Legal violation, discrimination, statistically significant, proof/proven, loophole, vulnerability, or confirmed problem.",
            "Direct channel is better or worse than Booking.com.",
            "Condition-equivalent net/base-rate claim unless the evidence fields explicitly support it.",
        ],
        "needs_ai04_review": True,
    }


def render_markdown(cards: list[dict[str, Any]]) -> str:
    lines = [
        "# Hotel Reply Data Cards - 2026-04-30",
        "",
        "Purpose: reply-support cards for hotel-specific follow-up. These cards are not full audit reports and must be reviewed by AI-04 before external use.",
        "",
        "**Fixed conditions:** 2026-06-15 to 2026-06-17, 2 adults, 1 room, Booking.com country views SG / US / GB where available.",
        "",
    ]
    for card in cards:
        lines.extend(
            [
                f"## {card['hotel']} - Reply Data Card",
                "",
                f"**Status:** {card['status']}",
                f"**Dates:** {card['dates']}",
                f"**Guests:** {card['occupancy']}",
                f"**Selected room:** {fmt(card['selected_room_title'])}",
                f"**Booking.com URL:** `{card['booking_url']}`",
                f"**Official direct URL:** `{fmt(card['official_direct_url'])}`",
                f"**Manifest:** `{fmt(card['booking_manifest_path'])}`",
                f"**Report:** `{fmt(card['booking_report_path'])}`",
                "",
                "### Booking.com x1 Diagnostic",
                "| Country view | Clean? | Price status | Displayed price | Normalized USD | Gross estimate | Taxes/fees note | Screenshot / crop |",
                "|---|---|---|---:|---:|---:|---|---|",
            ]
        )
        for row in card["booking_rows"]:
            shot = row["screenshot_path"] or "null"
            crop = row["target_crop_path"] or "null"
            lines.append(
                "| {country} | {clean} | {price_status} | {displayed} | {usd} | {gross} | {taxes} | screenshot: `{shot}`<br>crop: `{crop}` |".format(
                    country=row["country"],
                    clean=row["clean"],
                    price_status=fmt(row["price_observation_status"]),
                    displayed=fmt(row["displayed_price"]),
                    usd=fmt(row["normalized_usd"]),
                    gross=fmt(row["gross_estimate"]),
                    taxes=fmt(row["taxes_fees_note"]),
                    shot=shot,
                    crop=crop,
                )
            )
        verify = card["verification"]
        lines.extend(
            [
                "",
                "### Evidence Verification",
                f"- Clean / dirty-unverified: `{verify['clean']}/{verify['captures']}` clean, `{verify['dirty_or_unverified']}` dirty/unverified.",
                f"- Usable price observations: `{sum(1 for row in card['booking_rows'] if row['price_observation_status'] == 'usable_x1_price_observation')}/{len(card['booking_rows'])}`.",
                f"- HTML hashes: `{verify['html_hash_ok']}/{verify['captures']}`.",
                f"- Full-page screenshot hashes: `{verify['screenshot_hash_ok']}/{verify['captures']}`.",
                f"- Target crop hashes: `{verify['target_crop_hash_ok']}/{verify['captures']}`.",
                f"- Price-integrity hashes: `{verify['price_integrity_ok']}/{verify['observations']}`.",
                f"- Manifest sidecar ok: `{card['booking_manifest_sha256_sidecar_ok']}`.",
                f"- Report sidecar ok: `{card['booking_report_sha256_sidecar_ok']}`.",
                "",
                "### Direct-Site Comparator",
                "| Status | Room | Displayed price | Taxes/fees note | Screenshot |",
                "|---|---|---:|---|---|",
                f"| {card['direct_site_status']} | {fmt(card['direct_site_room_title'])} | {fmt(card['direct_site_displayed_price'])} | {card['direct_site_taxes_fees_note']} | `{fmt(card['direct_site_screenshot_path'])}` |",
                "",
                "### Sales-Safe Summary",
                f"One-line signal: {card['one_line_sales_signal']}",
                "",
                "Can say:",
            ]
        )
        lines.extend(f"- {item}" for item in card["can_say"])
        lines.append("")
        lines.append("Cannot say:")
        lines.extend(f"- {item}" for item in card["cannot_say"])
        lines.extend(
            [
                "",
                f"AI-04 review needed before external use: {'yes' if card['needs_ai04_review'] else 'no'}",
                "",
            ]
        )
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-md", type=Path, default=MD_OUTPUT)
    parser.add_argument("--output-json", type=Path, default=JSON_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cards = [build_card(target) for target in TARGETS]
    payload = {
        "schema_version": "hotel-reply-data-cards-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "claim_boundary": "x1 sales diagnostics only; AI-04 review required before external use.",
        "targets": [asdict(target) for target in TARGETS],
        "cards": cards,
    }
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(render_markdown(cards), encoding="utf-8", newline="\n")
    args.output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    md_sidecar = write_sha256_sidecar(args.output_md)
    json_sidecar = write_sha256_sidecar(args.output_json)
    print(json.dumps({
        "markdown": str(args.output_md),
        "markdown_sha256": str(md_sidecar),
        "json": str(args.output_json),
        "json_sha256": str(json_sidecar),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
