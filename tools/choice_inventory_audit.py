from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup


RUN_DIR = Path(r"F:\booking\artifacts\runs\plaza-cross-ocean-20260426095522")
TARGET_ROOM_ID = "5895802"

SCARCITY_SELECTORS = (
    ".only_x_left",
    ".thisRoomAvailabilityNew",
    ".urgency_message_red",
    ".top_scarcity",
)

STEERING_TOKENS = (
    "selected",
    "highlight",
    "recommended",
    "cheapest",
    "preferred",
    "genius",
)


def country_label(path: Path) -> str:
    parent = path.parent.name.lower()
    if parent.startswith("sg"):
        return "SG"
    if parent.startswith("us"):
        return "US"
    return parent.upper()


def to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    text = re.sub(r"[^0-9.\-]", "", str(value))
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def extract_json_array_after_key(text: str, key: str) -> list[dict[str, Any]]:
    key_index = text.find(key)
    if key_index < 0:
        return []
    start = text.find("[", key_index)
    if start < 0:
        return []

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : index + 1])
    return []


@dataclass(frozen=True)
class PageAudit:
    path: Path
    country: str
    usable: bool
    target_dom_order: tuple[str, ...]
    first_target_block: str | None
    first_target_suffix: str | None
    target_cheapest_blocks: tuple[str, ...]
    target_steering_markers: tuple[tuple[str, tuple[str, ...]], ...]
    target_select_defaults: tuple[tuple[str, str | None, str | None], ...]
    room_order: tuple[str, ...]
    room_signature: tuple[tuple[Any, ...], ...]
    cheapest_room: tuple[str, str, str] | None
    scarcity_messages: tuple[tuple[str | None, str], ...]
    target_inventory: tuple[tuple[str, str | None, str | None, str | None], ...]


def room_signature(rooms: list[dict[str, Any]]) -> tuple[tuple[Any, ...], ...]:
    signature = []
    for room_index, room in enumerate(rooms):
        blocks = []
        for block_index, block in enumerate(room.get("b_blocks") or []):
            blocks.append(
                (
                    block_index,
                    str(block.get("b_block_id")),
                    str(block.get("b_raw_price")),
                    str(block.get("b_mealplan_included_name")),
                    str(block.get("b_nr_stays")),
                )
            )
        signature.append(
            (
                room_index,
                str(room.get("b_id")),
                str(room.get("b_name")),
                int(room.get("b_has_room_inventory") or 0),
                tuple(blocks),
            )
        )
    return tuple(signature)


def audit_html(path: Path) -> PageAudit:
    country = country_label(path)
    if path.stat().st_size <= 0:
        return PageAudit(
            path=path,
            country=country,
            usable=False,
            target_dom_order=(),
            first_target_block=None,
            first_target_suffix=None,
            target_cheapest_blocks=(),
            target_steering_markers=(),
            target_select_defaults=(),
            room_order=(),
            room_signature=(),
            cheapest_room=None,
            scarcity_messages=(),
            target_inventory=(),
        )

    text = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(text, "lxml")
    rooms = extract_json_array_after_key(text, "b_rooms_available_and_soldout:")

    target_rows = [
        row
        for row in soup.find_all("tr", attrs={"data-block-id": True})
        if str(row.get("data-block-id", "")).startswith(f"{TARGET_ROOM_ID}_")
    ]
    target_dom_order = tuple(str(row.get("data-block-id")) for row in target_rows)
    first_target_block = target_dom_order[0] if target_dom_order else None
    first_target_suffix = None
    if first_target_block:
        parts = first_target_block.split("_")
        if len(parts) >= 4:
            first_target_suffix = parts[3]

    cheapest_blocks = []
    steering_markers = []
    select_defaults = []
    for row in target_rows:
        block_id = str(row.get("data-block-id"))
        class_text = " ".join(str(cls) for cls in row.get("class", []))
        text_blob = " ".join(row.get_text(" ", strip=True).split())
        marker_tokens = tuple(
            token
            for token in STEERING_TOKENS
            if token in class_text.lower() or token in text_blob.lower()
        )
        if "cheapest" in marker_tokens:
            cheapest_blocks.append(block_id)
        steering_markers.append((block_id, marker_tokens))

        select = row.find("select")
        selected_option = None
        first_option = None
        if select:
            options = select.find_all("option")
            if options:
                first_option = str(options[0].get("value"))
            selected = select.find("option", selected=True)
            selected_option = str(selected.get("value")) if selected else None
        select_defaults.append((block_id, first_option, selected_option))

    room_order = tuple(str(room.get("b_id")) for room in rooms)

    cheapest_room = None
    all_prices = []
    for room in rooms:
        for block in room.get("b_blocks") or []:
            raw_price = to_decimal(block.get("b_raw_price"))
            if raw_price is not None:
                all_prices.append((raw_price, str(room.get("b_id")), str(room.get("b_name"))))
    if all_prices:
        price, room_id, room_name = min(all_prices)
        cheapest_room = (room_id, room_name, f"{price.quantize(Decimal('0.01'))}")

    scarcity_messages = []
    seen_scarcity = set()
    for selector in SCARCITY_SELECTORS:
        for element in soup.select(selector):
            message = " ".join(element.get_text(" ", strip=True).split())
            if not message:
                continue
            row = element.find_parent("tr", attrs={"data-block-id": True})
            block_id = str(row.get("data-block-id")) if row else None
            key = (block_id, message)
            if key not in seen_scarcity:
                seen_scarcity.add(key)
                scarcity_messages.append(key)

    target_inventory = []
    for room in rooms:
        if str(room.get("b_id")) != TARGET_ROOM_ID:
            continue
        for block in room.get("b_blocks") or []:
            target_inventory.append(
                (
                    str(block.get("b_block_id")),
                    str(block.get("b_raw_price")),
                    str(block.get("b_mealplan_included_name")),
                    str(block.get("b_nr_stays")),
                )
            )

    return PageAudit(
        path=path,
        country=country,
        usable=True,
        target_dom_order=target_dom_order,
        first_target_block=first_target_block,
        first_target_suffix=first_target_suffix,
        target_cheapest_blocks=tuple(cheapest_blocks),
        target_steering_markers=tuple(steering_markers),
        target_select_defaults=tuple(select_defaults),
        room_order=room_order,
        room_signature=room_signature(rooms),
        cheapest_room=cheapest_room,
        scarcity_messages=tuple(scarcity_messages),
        target_inventory=tuple(target_inventory),
    )


def collect_pages() -> list[PageAudit]:
    audits = []
    for path in sorted(RUN_DIR.rglob("*.html")):
        audits.append(audit_html(path))
    return audits


def count_by_country(audits: list[PageAudit], attr: str) -> dict[str, Counter]:
    result: dict[str, Counter] = defaultdict(Counter)
    for audit in audits:
        if not audit.usable:
            continue
        result[audit.country][getattr(audit, attr)] += 1
    return result


def print_counter(title: str, counters: dict[str, Counter]) -> None:
    print(f"\n=== {title} ===")
    for country in ("SG", "US"):
        print(country)
        for value, count in counters.get(country, Counter()).most_common():
            print(f"  {count} x {value}")


def main() -> None:
    audits = collect_pages()
    usable = [audit for audit in audits if audit.usable]

    print(f"RUN_DIR: {RUN_DIR}")
    print(f"HTML files: {len(audits)}")
    print(f"Usable HTML files: {len(usable)}")
    print("Usable by country:", dict(Counter(audit.country for audit in usable)))
    empty = [audit.path for audit in audits if not audit.usable]
    if empty:
        print("Empty/unusable HTML:")
        for path in empty:
            print(f"  {path}")

    print_counter(
        "Dimension 1 - target room DOM order",
        count_by_country(usable, "target_dom_order"),
    )
    print_counter(
        "Dimension 1 - first target suffix",
        count_by_country(usable, "first_target_suffix"),
    )
    print_counter(
        "Dimension 1 - cheapest-marked target blocks",
        count_by_country(usable, "target_cheapest_blocks"),
    )
    print_counter(
        "Dimension 1 - target select defaults (block, first option, explicit selected)",
        count_by_country(usable, "target_select_defaults"),
    )
    print_counter(
        "Dimension 1 - target row steering markers",
        count_by_country(usable, "target_steering_markers"),
    )

    print_counter(
        "Dimension 3 - all room order",
        count_by_country(usable, "room_order"),
    )
    print_counter(
        "Dimension 3 - cheapest room",
        count_by_country(usable, "cheapest_room"),
    )
    print_counter(
        "Dimension 3 - target room inventory blocks",
        count_by_country(usable, "target_inventory"),
    )

    room_signature_counts = count_by_country(usable, "room_signature")
    print("\n=== Dimension 3 - room inventory signature identical? ===")
    sg_signatures = set(room_signature_counts.get("SG", Counter()))
    us_signatures = set(room_signature_counts.get("US", Counter()))
    print(f"SG unique signatures: {len(sg_signatures)}")
    print(f"US unique signatures: {len(us_signatures)}")
    print(f"Signature sets equal: {sg_signatures == us_signatures}")

    print("\n=== Dimension 3 - scarcity messages by country ===")
    scarcity_by_country: dict[str, Counter] = defaultdict(Counter)
    for audit in usable:
        for block_id, message in audit.scarcity_messages:
            room_id = block_id.split("_", 1)[0] if block_id else "UNKNOWN"
            scarcity_by_country[audit.country][(room_id, message)] += 1
    for country in ("SG", "US"):
        print(country)
        for (room_id, message), count in scarcity_by_country.get(country, Counter()).most_common():
            print(f"  {count} x room={room_id} message={message}")


if __name__ == "__main__":
    main()
