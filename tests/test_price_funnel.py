"""Derived price-funnel artifact tests."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_ROOT = PROJECT_ROOT / "scripts"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from make_price_funnel import (  # noqa: E402
    build_price_funnel,
    render_price_funnel_markdown,
    write_price_funnel_artifacts,
)


def test_price_funnel_derives_legacy_base_rate_fields(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    extraction_dir = run_dir / "extractions"
    extraction_dir.mkdir(parents=True)
    _write_extraction(
        extraction_dir / "sg.extraction_result.json",
        {
            "proxy_country": "SG",
            "normalized_usd_price": 5671.36,
            "gross_price_usd_estimate": 5671.36,
            "raw_currency": "SGD",
            "raw_price": 7664.0,
            "taxes_included": True,
            "taxes_fees_texts": [
                "S$ 7,664 Includes taxes and charges Free cancellation"
            ],
            "offer_block_text": (
                "Price S$ 7,664 Includes taxes and charges "
                "Free cancellation before 13 June 2026"
            ),
        },
    )
    _write_extraction(
        extraction_dir / "us.extraction_result.json",
        {
            "proxy_country": "US",
            "normalized_usd_price": 5220.0,
            "gross_price_usd_estimate": 6000.95,
            "raw_currency": "USD",
            "raw_price": 5220.0,
            "taxes_included": False,
            "taxes_fees_texts": [
                "2 nights Included: US$ 65 Resort fee per night "
                "Excluded: US$ 5.5 City tax per night, 14.75 % Tax"
            ],
            "offer_block_text": (
                "Price US$5,220 2 nights Included: US$ 65 Resort fee per night "
                "Excluded: US$ 5.5 City tax per night, 14.75 % Tax"
            ),
        },
    )

    payload = build_price_funnel(run_dir)

    assert payload["countries"]["SG"]["base_rate_usd"] == [None]
    assert payload["countries"]["US"]["base_rate_usd"] == [5090.0]
    assert payload["countries"]["US"]["included_mandatory_fees_usd"] == [130.0]
    markdown = render_price_funnel_markdown(payload)
    assert "US gross-estimate" in markdown
    assert "base-rate not computable" in markdown


def test_price_funnel_writes_hash_sidecars(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    extraction_dir = run_dir / "extractions"
    extraction_dir.mkdir(parents=True)
    _write_extraction(
        extraction_dir / "us.extraction_result.json",
        {
            "proxy_country": "US",
            "normalized_usd_price": 5220.0,
            "gross_price_usd_estimate": 6000.95,
            "base_price_usd_estimate": 5090.0,
            "included_mandatory_fees_usd": 130.0,
        },
    )

    json_path, md_path = write_price_funnel_artifacts(run_dir)

    for path in [json_path, md_path]:
        sidecar = path.with_suffix(path.suffix + ".sha256")
        assert sidecar.exists()
        assert sidecar.read_text(encoding="ascii").strip() == hashlib.sha256(
            path.read_bytes()
        ).hexdigest()


def _write_extraction(path: Path, extraction: dict[str, object]) -> None:
    path.write_text(
        json.dumps({"extraction": extraction}, indent=2, sort_keys=True),
        encoding="utf-8",
    )

