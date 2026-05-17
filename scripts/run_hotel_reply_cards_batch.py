"""Run Booking.com x1 diagnostics for hotel reply data cards.

This is a sales-reply support batch, not a statistical audit. Each run still
uses the normal evidence pipeline so HTML, screenshot, hashes, manifest, and
report artifacts are preserved by the core system.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
RUN_LOG_DIR = PROJECT_ROOT / "artifacts" / "run-logs"
PROGRESS_PATH = RUN_LOG_DIR / "hotel_reply_cards_batch_20260430.progress.jsonl"


@dataclass(frozen=True)
class HotelTarget:
    slug: str
    name: str
    market: str
    booking_url: str
    target_room_title: str


HOTELS: list[HotelTarget] = [
    HotelTarget(
        "upper-house",
        "The Upper House",
        "HK",
        "https://www.booking.com/hotel/hk/the-upper-house.html",
        "Studio 70",
    ),
    HotelTarget(
        "the-murray",
        "The Murray, Hong Kong, a Niccolo Hotel",
        "HK",
        "https://www.booking.com/hotel/hk/the-murray-hong-kong-a-niccolo.html",
        "N1 Deluxe",
    ),
    HotelTarget(
        "singapore-edition",
        "The Singapore EDITION",
        "SG",
        "https://www.booking.com/hotel/sg/the-singapore-edition.html",
        "Guest Room",
    ),
    HotelTarget(
        "mandarin-oriental-singapore",
        "Mandarin Oriental, Singapore",
        "SG",
        "https://www.booking.com/hotel/sg/mandarin-oriental-singapore.html",
        "Deluxe Room",
    ),
    HotelTarget(
        "raffles-singapore",
        "Raffles Singapore",
        "SG",
        "https://www.booking.com/hotel/sg/raffles.html",
        "State Room Suite",
    ),
    HotelTarget(
        "fullerton-singapore",
        "The Fullerton Hotel Singapore",
        "SG",
        "https://www.booking.com/hotel/sg/the-fullerton-singapore.html",
        "Heritage Room",
    ),
    HotelTarget(
        "shangri-la-singapore",
        "Shangri-La Singapore",
        "SG",
        "https://www.booking.com/hotel/sg/shangri-la-hotel-singapore.html",
        "Tower Wing Deluxe",
    ),
    HotelTarget(
        "st-regis-hong-kong",
        "The St. Regis Hong Kong",
        "HK",
        "https://www.booking.com/hotel/hk/the-st-regis-hong-kong.html",
        "Deluxe Room",
    ),
    HotelTarget(
        "four-seasons-hong-kong",
        "Four Seasons Hotel Hong Kong",
        "HK",
        "https://www.booking.com/hotel/hk/four-seasons-hong-kong.html",
        "Deluxe Harbour View",
    ),
    HotelTarget(
        "landmark-mandarin-hong-kong",
        "The Landmark Mandarin Oriental, Hong Kong",
        "HK",
        "https://www.booking.com/hotel/hk/the-landmark-mandarin-oriental.html",
        "L450 Superior",
    ),
    HotelTarget(
        "mandarin-oriental-hong-kong",
        "Mandarin Oriental, Hong Kong",
        "HK",
        "https://www.booking.com/hotel/hk/mandarin-oriental.html",
        "City View",
    ),
    HotelTarget(
        "four-seasons-singapore",
        "Four Seasons Hotel Singapore",
        "SG",
        "https://www.booking.com/hotel/sg/four-seasons-singapore.html",
        "Deluxe Room",
    ),
]


def booking_url_with_inputs(raw_url: str) -> str:
    split = urlsplit(raw_url)
    pairs = dict(parse_qsl(split.query, keep_blank_values=False))
    pairs.update(
        {
            "checkin": "2026-06-15",
            "checkout": "2026-06-17",
            "group_adults": "2",
            "group_children": "0",
            "no_rooms": "1",
        }
    )
    return urlunsplit(
        (split.scheme, split.netloc, split.path, urlencode(pairs), "")
    )


def latest_existing_run(slug: str) -> Path | None:
    run_root = PROJECT_ROOT / "artifacts" / "runs"
    matches = sorted(run_root.glob(f"replycard-{slug}-20260430T*"))
    return matches[-1] if matches else None


def run_one(hotel: HotelTarget, countries: str, skip_existing: bool) -> dict[str, object]:
    existing = latest_existing_run(hotel.slug)
    if skip_existing and existing is not None:
        return {
            "hotel": hotel.name,
            "slug": hotel.slug,
            "experiment_id": existing.name,
            "returncode": 0,
            "skipped_existing": True,
        }

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    experiment_id = f"replycard-{hotel.slug}-{stamp}"
    out_log = RUN_LOG_DIR / f"{experiment_id}.out.log"
    err_log = RUN_LOG_DIR / f"{experiment_id}.err.log"
    RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "shadowbuyer.main",
        "--target-url",
        booking_url_with_inputs(hotel.booking_url),
        "--target-room-title",
        hotel.target_room_title,
        "--countries",
        countries,
        "--repetitions",
        "1",
        "--sampling-window-seconds",
        "300",
        "--max-workers",
        "1",
        "--jitter-max-ms",
        "500",
        "--connect-timeout-seconds",
        "120",
        "--total-timeout-seconds",
        "180",
        "--experiment-id",
        experiment_id,
        "--study-phase",
        "robustness",
        "--time-window-label",
        "hotel_reply_card_x1",
        "--disable-neo4j",
        "--log-level",
        "INFO",
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC_ROOT)

    with out_log.open("w", encoding="utf-8") as out_fh, err_log.open(
        "w",
        encoding="utf-8",
    ) as err_fh:
        proc = subprocess.run(
            cmd,
            cwd=PROJECT_ROOT,
            env=env,
            stdout=out_fh,
            stderr=err_fh,
            text=True,
            check=False,
        )

    return {
        "hotel": hotel.name,
        "slug": hotel.slug,
        "experiment_id": experiment_id,
        "returncode": proc.returncode,
        "target_room_title": hotel.target_room_title,
        "booking_url": booking_url_with_inputs(hotel.booking_url),
        "stdout_log": str(out_log),
        "stderr_log": str(err_log),
        "skipped_existing": False,
    }


def write_progress(record: dict[str, object]) -> None:
    RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)
    with PROGRESS_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--countries", default="SG,US,GB")
    parser.add_argument("--start", type=int, default=1, help="1-based start index")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--slug", default=None, help="Run only one hotel slug")
    parser.add_argument("--skip-existing", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    hotels = HOTELS
    if args.slug:
        hotels = [hotel for hotel in hotels if hotel.slug == args.slug]
    else:
        start = max(args.start, 1) - 1
        end = None if args.limit is None else start + max(args.limit, 0)
        hotels = hotels[start:end]

    if not hotels:
        raise SystemExit("No hotels selected")

    for index, hotel in enumerate(hotels, start=1):
        record = {
            "event": "start",
            "batch_index": index,
            "hotel": hotel.name,
            "slug": hotel.slug,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        write_progress(record)
        print(json.dumps(record, ensure_ascii=False), flush=True)
        result = run_one(hotel, args.countries, args.skip_existing)
        result["event"] = "complete"
        result["completed_at"] = datetime.now(timezone.utc).isoformat()
        write_progress(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
