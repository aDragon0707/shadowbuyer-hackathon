from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


CSV_PATH = Path(
    r"F:\booking\artifacts\runs\plaza-cross-ocean-20260426095522\backend_fragments_b_id_5895802.csv"
)

CHARGE_COLUMNS = (
    "included_charges_raw",
    "excluded_charges_raw",
    "conditional_charges_raw",
)


def to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "")
    text = re.sub(r"[^0-9.\-]", "", text)
    if text in {"", ".", "-", "-."}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_charge_json(raw: str, column: str, row_index: int) -> list[dict[str, Any]]:
    if raw is None or raw == "":
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"row {row_index}: invalid JSON in {column}: {exc}") from exc
    if parsed is None:
        return []
    if not isinstance(parsed, list):
        raise ValueError(f"row {row_index}: {column} should be a JSON list")
    charges: list[dict[str, Any]] = []
    for charge_index, item in enumerate(parsed):
        if not isinstance(item, dict):
            raise ValueError(
                f"row {row_index}: {column}[{charge_index}] should be a JSON object"
            )
        charges.append(item)
    return charges


@dataclass(frozen=True)
class ChargeLine:
    country: str
    sample_id: str
    row_index: int
    column: str
    name: str
    alt_name: str
    charge_type: str
    raw_value: Decimal | None
    display_value: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.column, self.name, self.alt_name, self.charge_type)


def quantize_money(value: Decimal | None) -> str:
    if value is None:
        return "NULL"
    return f"{value.quantize(Decimal('0.01'))}"


def quantize_ratio(value: Decimal | None) -> str:
    if value is None:
        return "NULL"
    return f"{value.quantize(Decimal('0.0001'))}%"


def load_rows() -> list[dict[str, str]]:
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def extract_charge_lines(rows: list[dict[str, str]]) -> list[ChargeLine]:
    lines: list[ChargeLine] = []
    for row_index, row in enumerate(rows, start=1):
        for column in CHARGE_COLUMNS:
            for item in parse_charge_json(row.get(column, ""), column, row_index):
                lines.append(
                    ChargeLine(
                        country=row.get("country", ""),
                        sample_id=row.get("sample_id", ""),
                        row_index=row_index,
                        column=column,
                        name=str(item.get("b_copy", "")),
                        alt_name=str(item.get("b_copy_alt", "")),
                        charge_type=str(item.get("b_type", "")),
                        raw_value=to_decimal(item.get("b_raw_value")),
                        display_value=str(item.get("b_value", "")),
                    )
                )
    return lines


def sum_values(values: list[Decimal | None]) -> Decimal | None:
    if any(value is None for value in values):
        return None
    return sum((value for value in values if value is not None), Decimal("0"))


def summarize_charge_matrix(lines: list[ChargeLine]) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    matrix: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    grouped: dict[tuple[str, str, str, str], dict[str, list[ChargeLine]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for line in lines:
        grouped[line.key][line.country].append(line)

    for key, countries in sorted(grouped.items()):
        row: dict[str, Any] = {"key": key, "countries": {}}
        for country, country_lines in countries.items():
            values = [line.raw_value for line in country_lines]
            row["countries"][country] = {
                "count": len(country_lines),
                "unique_raw_values": sorted({quantize_money(value) for value in values}),
                "sum_raw": sum_values(values),
                "displays": sorted({line.display_value for line in country_lines}),
                "sample_ids": sorted({line.sample_id for line in country_lines}),
            }
        matrix[key] = row
    return matrix


def row_charge_summary(rows: list[dict[str, str]], lines: list[ChargeLine]) -> list[dict[str, Any]]:
    by_row: dict[int, list[ChargeLine]] = defaultdict(list)
    for line in lines:
        by_row[line.row_index].append(line)

    summaries: list[dict[str, Any]] = []
    for row_index, row in enumerate(rows, start=1):
        subtotal = to_decimal(row.get("subtotal_raw"))
        base_per_night = to_decimal(row.get("base_per_night_raw"))
        total = to_decimal(row.get("total_raw"))
        excluded_amount = to_decimal(row.get("excluded_charges_amount"))

        charge_values = [line.raw_value for line in by_row.get(row_index, [])]
        all_charges = sum_values(charge_values) if charge_values else Decimal("0")

        excluded_lines = [
            line.raw_value
            for line in by_row.get(row_index, [])
            if line.column == "excluded_charges_raw"
        ]
        excluded_sum = sum_values(excluded_lines) if excluded_lines else Decimal("0")

        denominator = subtotal
        all_charge_ratio = None
        excluded_ratio = None
        if denominator is not None and denominator != 0:
            all_charge_ratio = (all_charges / denominator) * Decimal("100")
            excluded_ratio = (excluded_sum / denominator) * Decimal("100")

        inferred_nights = None
        if subtotal is not None and base_per_night not in (None, Decimal("0")):
            inferred_nights = subtotal / base_per_night

        summaries.append(
            {
                "row_index": row_index,
                "country": row.get("country", ""),
                "sample_id": row.get("sample_id", ""),
                "b_block_id": row.get("b_block_id", ""),
                "b_rate_suffix": row.get("b_rate_suffix", ""),
                "base_per_night_raw": base_per_night,
                "subtotal_raw": subtotal,
                "inferred_nights": inferred_nights,
                "total_raw": total,
                "excluded_charges_amount": excluded_amount,
                "json_excluded_sum": excluded_sum,
                "json_all_charge_sum": all_charges,
                "hidden_excluded_ratio": excluded_ratio,
                "hidden_all_charge_ratio": all_charge_ratio,
            }
        )
    return summaries


def signature_for_row(row_index: int, lines: list[ChargeLine]) -> tuple[tuple[str, str, str, str, str], ...]:
    row_lines = [line for line in lines if line.row_index == row_index]
    return tuple(
        sorted(
            (
                line.column,
                line.name,
                line.alt_name,
                line.charge_type,
                quantize_money(line.raw_value),
            )
            for line in row_lines
        )
    )


def print_matrix(matrix: dict[tuple[str, str, str, str], dict[str, Any]]) -> None:
    print("\n=== TAX MATRIX: charge item comparison ===")
    for key, item in matrix.items():
        column, name, alt_name, charge_type = key
        print(f"\n[{column}] {name} | alt={alt_name} | type={charge_type}")
        for country in ("SG", "US"):
            data = item["countries"].get(country)
            if not data:
                print(f"  {country}: ABSENT")
                continue
            print(
                "  "
                f"{country}: count={data['count']} "
                f"unique_b_raw_value={data['unique_raw_values']} "
                f"sum_b_raw_value={quantize_money(data['sum_raw'])} "
                f"display={data['displays']}"
            )


def print_hidden_ratios(summaries: list[dict[str, Any]]) -> None:
    print("\n=== HIDDEN TAX RATIO BY ROW ===")
    print(
        "row,country,sample_id,subtotal_raw,total_raw,"
        "excluded_json_sum,all_charge_json_sum,excluded_ratio,all_charge_ratio"
    )
    for item in summaries:
        print(
            ",".join(
                [
                    str(item["row_index"]),
                    item["country"],
                    item["sample_id"],
                    quantize_money(item["subtotal_raw"]),
                    quantize_money(item["total_raw"]),
                    quantize_money(item["json_excluded_sum"]),
                    quantize_money(item["json_all_charge_sum"]),
                    quantize_ratio(item["hidden_excluded_ratio"]),
                    quantize_ratio(item["hidden_all_charge_ratio"]),
                ]
            )
        )


def detect_outliers(
    rows: list[dict[str, str]], lines: list[ChargeLine], summaries: list[dict[str, Any]]
) -> list[str]:
    findings: list[str] = []
    matrix = summarize_charge_matrix(lines)

    for key, item in matrix.items():
        countries = item["countries"]
        if set(countries) != {"SG", "US"}:
            findings.append(f"Presence mismatch for {key}: countries={sorted(countries)}")
            continue
        sg = countries["SG"]
        us = countries["US"]
        for field in ("count", "unique_raw_values", "displays"):
            if sg[field] != us[field]:
                findings.append(
                    f"Matrix mismatch for {key}: SG {field}={sg[field]} vs US {field}={us[field]}"
                )

    by_country = defaultdict(list)
    for item in summaries:
        by_country[item["country"]].append(item)

    comparable_fields = (
        "subtotal_raw",
        "total_raw",
        "excluded_charges_amount",
        "json_excluded_sum",
        "json_all_charge_sum",
        "hidden_excluded_ratio",
        "hidden_all_charge_ratio",
    )

    for field in comparable_fields:
        sg_values = sorted(quantize_ratio(row[field]) if "ratio" in field else quantize_money(row[field]) for row in by_country["SG"])
        us_values = sorted(quantize_ratio(row[field]) if "ratio" in field else quantize_money(row[field]) for row in by_country["US"])
        if sg_values != us_values:
            findings.append(f"Distribution mismatch for {field}: SG={sg_values} vs US={us_values}")

    row_signatures = {
        row_index: signature_for_row(row_index, lines) for row_index in range(1, len(rows) + 1)
    }
    signatures_by_country = defaultdict(list)
    for row_index, row in enumerate(rows, start=1):
        signatures_by_country[row.get("country", "")].append(row_signatures[row_index])
    if sorted(signatures_by_country["SG"]) != sorted(signatures_by_country["US"]):
        findings.append("Per-row charge signature multiset mismatch between SG and US")

    for item in summaries:
        excluded_amount = item["excluded_charges_amount"]
        excluded_sum = item["json_excluded_sum"]
        if excluded_amount is not None and excluded_sum is not None:
            if not math.isclose(float(excluded_amount), float(excluded_sum), abs_tol=0.005):
                findings.append(
                    "Row excluded amount mismatch: "
                    f"row={item['row_index']} country={item['country']} "
                    f"column={quantize_money(excluded_amount)} json_sum={quantize_money(excluded_sum)}"
                )

    return findings


def main() -> None:
    rows = load_rows()
    lines = extract_charge_lines(rows)
    matrix = summarize_charge_matrix(lines)
    summaries = row_charge_summary(rows, lines)
    findings = detect_outliers(rows, lines, summaries)

    print(f"CSV: {CSV_PATH}")
    print(f"Rows: {len(rows)}")
    print(f"Countries: {sorted({row.get('country', '') for row in rows})}")
    print(f"Charge lines parsed: {len(lines)}")

    country_counts = defaultdict(int)
    for row in rows:
        country_counts[row.get("country", "")] += 1
    print(f"Rows by country: {dict(sorted(country_counts.items()))}")

    print_matrix(matrix)
    print_hidden_ratios(summaries)

    print("\n=== OUTLIER CHECK ===")
    if findings:
        for finding in findings:
            print(f"- {finding}")
    else:
        print("- No charge-item presence, amount, display, ratio, or signature mismatch found.")


if __name__ == "__main__":
    main()
