"""Command-line entry point for the Booking audit pipeline."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.coordinator import Coordinator
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.worker import BookingWorker
from shadowbuyer.config import Settings, get_settings
from shadowbuyer.graph.loader import Neo4jLoader
from shadowbuyer.models.experiment import ExperimentConfig, GeoTarget, JitterPolicy
from shadowbuyer.models.metadata import GeoPreflightRecord
from shadowbuyer.models.metadata import StudyDesignMetadata
from shadowbuyer.net.headers import DEFAULT_FINGERPRINT, build_headers
from shadowbuyer.net.renderer import PlaywrightRenderer
from shadowbuyer.net.unlocker import FetchResult, UnlockerClient
from shadowbuyer.net.url_policy import strip_forced_currency_params
from shadowbuyer.storage.evidence import EvidenceManager


DEFAULT_GRAPH_WAIT_SECONDS = 5.0
DEFAULT_GEO_PREFLIGHT_URL = "https://lumtest.com/myip.json"

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the shadowbuyer Booking UI disparity audit pipeline.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Use conservative smoke defaults unless explicitly overridden.",
    )
    parser.add_argument(
        "--target-url",
        default=None,
        help=(
            "Target URL or URL template. {country} and {COUNTRY} are supported. "
            "Defaults to a dated Paris one-night Booking search."
        ),
    )
    parser.add_argument(
        "--target-room-title",
        default=None,
        help=(
            "Optional exact room title used to gate extraction to the same offer "
            "block, for example 'Grand Luxe Room'."
        ),
    )
    parser.add_argument(
        "--countries",
        default=None,
        help="Comma-separated ISO alpha-2 countries, for example US,SG.",
    )
    parser.add_argument(
        "--us-zip-targets",
        default=None,
        help=(
            "Comma-separated US ZIP targets for demographic audits, e.g. "
            "94027:atherton_high_income,90011:los_angeles_low_income,95834:sacramento_control."
        ),
    )
    parser.add_argument(
        "--repetitions",
        type=int,
        default=None,
        help="Repeated samples per country.",
    )
    parser.add_argument(
        "--sampling-window-seconds",
        type=int,
        default=None,
        help="Bounded experiment window in seconds.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=None,
        help="Active worker cap. The 1-3-1 topology requires <= 3.",
    )
    parser.add_argument(
        "--jitter-max-ms",
        type=int,
        default=None,
        help="Maximum dispatch-only jitter in milliseconds.",
    )
    parser.add_argument(
        "--connect-timeout-seconds",
        type=int,
        default=None,
        help="Unlocker/proxy connect and socket-read timeout per request.",
    )
    parser.add_argument(
        "--total-timeout-seconds",
        type=int,
        default=None,
        help="Unlocker/proxy total timeout per request.",
    )
    parser.add_argument(
        "--experiment-id",
        default=None,
        help="Optional explicit experiment id.",
    )
    parser.add_argument(
        "--study-phase",
        default="cross_section",
        choices=[
            "cross_section",
            "time_stability",
            "third_country_control",
            "dynamic_requery",
            "checkin_proximity",
            "robustness",
        ],
        help="Research design phase persisted into report/manifest metadata.",
    )
    parser.add_argument(
        "--time-window-label",
        default=None,
        help="Human label for longitudinal windows, e.g. baseline, peak, off_peak, 24h_repeat.",
    )
    parser.add_argument(
        "--longitudinal-anchor-experiment-id",
        default=None,
        help="Prior experiment id this run replicates or extends.",
    )
    parser.add_argument(
        "--dynamic-trigger",
        default=None,
        help="Optional dynamic trigger under test, e.g. repeated_query or checkin_proximity.",
    )
    parser.add_argument(
        "--headful",
        action="store_true",
        help="Run the renderer with a visible browser window for UI debugging.",
    )
    parser.add_argument(
        "--disable-neo4j",
        action="store_true",
        help="Disable downstream graph ingestion for this run.",
    )
    parser.add_argument(
        "--skip-geo-preflight",
        action="store_true",
        help="Skip regional exit-country preflight. Not recommended for audit runs.",
    )
    parser.add_argument(
        "--geo-preflight-url",
        default=DEFAULT_GEO_PREFLIGHT_URL,
        help="URL that returns exit IP geography JSON before Booking capture.",
    )
    parser.add_argument(
        "--graph-wait-seconds",
        type=float,
        default=DEFAULT_GRAPH_WAIT_SECONDS,
        help="Bounded shutdown wait for async Neo4j ingestion.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console log level.",
    )
    return parser


async def run_cli(args: argparse.Namespace) -> dict[str, Any]:
    settings = get_settings()
    _assert_runtime_ready(settings)

    config = _experiment_config(args, settings)
    logger.info(
        "Starting experiment %s: countries=%s repetitions=%d max_workers=%d",
        config.experiment_id,
        ",".join(config.countries),
        config.repetitions_per_country,
        config.max_workers,
    )

    evidence_manager = EvidenceManager(
        settings.artifacts_root,
        audit_log_path=settings.audit_log_path,
    )
    neo4j_loader = Neo4jLoader.from_settings(enabled=not args.disable_neo4j)

    # Unlocker connection is established before any renderer launches. This
    # keeps local proxy environment drift outside the capture path.
    geo_preflight: list[dict[str, Any]] = []
    unlocker_connect_timeout = args.connect_timeout_seconds or max(
        int(settings.request_timeout_seconds),
        90,
    )
    unlocker_total_timeout = args.total_timeout_seconds or max(
        unlocker_connect_timeout + 30,
        120,
    )

    async with UnlockerClient(
        timeout_seconds=unlocker_connect_timeout,
        total_timeout_seconds=unlocker_total_timeout,
    ) as unlocker:
        if not args.skip_geo_preflight:
            geo_preflight = await _geo_preflight(
                unlocker,
                evidence_manager,
                config,
                args.geo_preflight_url,
            )
            config.geo_preflight_records = [
                GeoPreflightRecord.model_validate(record)
                for record in geo_preflight
            ]
            logger.info("Geo preflight passed: %s", geo_preflight)
        renderer = PlaywrightRenderer(
            output_root=settings.artifacts_root / "runs",
            timeout_ms=settings.renderer_timeout_ms,
            full_page=True,
            headless=not args.headful,
        )
        workers = [
            BookingWorker(
                agent_id=f"booking-worker-{index + 1}",
                renderer=renderer,
                unlocker=unlocker,
                evidence_manager=evidence_manager,
                artifacts_root=settings.artifacts_root,
                retry_attempts=settings.retry_attempts,
                retry_backoff_seconds=settings.retry_backoff_seconds,
            )
            for index in range(config.max_workers)
        ]
        coordinator = Coordinator(
            workers=workers,
            extraction_reviewer=ExtractionReviewer(
                reviewer_id="extraction-reviewer",
                llm_model=settings.llm_model,
                llm_api_key=settings.openai_api_key or settings.anthropic_api_key,
                llm_base_url=settings.llm_base_url,
                llm_max_tokens=settings.llm_max_tokens,
                use_screenshot=True,
                target_room_title=config.target_room_title,
            ),
            audit_reviewer=AuditReviewer(
                reviewer_id="audit-reviewer",
                significance_alpha=settings.stats_alpha,
            ),
            neo4j_loader=neo4j_loader,
            evidence_manager=evidence_manager,
        )

        report = await coordinator.run_experiment(config)
        await _bounded_graph_shutdown(coordinator, args.graph_wait_seconds)

    await neo4j_loader.close()

    integrity = _verify_manifest(
        report.evidence_manifest_path,
        report.evidence_manifest_sha256,
    )
    return {
        "experiment_id": report.experiment_id,
        "report_id": report.report_id,
        "countries": report.countries,
        "n_total_samples": report.n_total_samples,
        "labels": [label.value for label in report.labels],
        "primary_p_value": report.primary_p_value,
        "is_significant": report.is_significant,
        "repeated_sampling_used": report.repeated_sampling_used,
        "fingerprint_controlled": report.fingerprint_controlled,
        "jitter_disclosed": report.jitter_disclosed,
        "evidence_manifest_path": (
            str(report.evidence_manifest_path)
            if report.evidence_manifest_path
            else None
        ),
        "evidence_manifest_sha256": report.evidence_manifest_sha256,
        "report_sha256": report.report_sha256,
        "fx_rate_records": [
            record.model_dump(mode="json") for record in report.fx_rate_records
        ],
        "study_design": report.study_design.model_dump(mode="json"),
        "regulatory_context_records": [
            record.model_dump(mode="json")
            for record in report.regulatory_context_records
        ],
        "due_diligence_checklist": [
            item.model_dump(mode="json") for item in report.due_diligence_checklist
        ],
        "integrity": integrity,
        "geo_preflight": geo_preflight,
    }


def _experiment_config(
    args: argparse.Namespace,
    settings: Settings,
) -> ExperimentConfig:
    if args.smoke_test:
        default_countries = "US"
        default_repetitions = 1
        default_workers = min(2, settings.worker_count)
        default_window = min(settings.sampling_window_seconds, 120)
        default_jitter = min(settings.dispatch_jitter_max_ms, 500)
    else:
        default_countries = settings.default_countries
        default_repetitions = settings.default_repetitions
        default_workers = settings.worker_count
        default_window = settings.sampling_window_seconds
        default_jitter = settings.dispatch_jitter_max_ms

    geo_targets = _parse_geo_targets(args)
    countries = _countries_from_geo_targets(geo_targets) if geo_targets else _parse_countries(
        args.countries or default_countries
    )
    repetitions = args.repetitions or default_repetitions
    max_workers = args.max_workers or default_workers
    if max_workers > 3:
        raise ValueError("max-workers must be <= 3 to preserve 1-3-1 topology")
    if repetitions < 1:
        raise ValueError("repetitions must be >= 1")

    experiment_id = args.experiment_id or _default_experiment_id(args.smoke_test)
    jitter_max_ms = args.jitter_max_ms if args.jitter_max_ms is not None else default_jitter
    sampling_window = (
        args.sampling_window_seconds
        if args.sampling_window_seconds is not None
        else default_window
    )

    return ExperimentConfig(
        experiment_id=experiment_id,
        target_url_template=args.target_url or _default_target_url(),
        countries=countries,
        geo_targets=geo_targets,
        repetitions_per_country=repetitions,
        sampling_window_seconds=sampling_window,
        fingerprint_profile=DEFAULT_FINGERPRINT,
        jitter_policy=JitterPolicy(
            enabled=jitter_max_ms > 0,
            max_ms=jitter_max_ms,
        ),
        max_workers=max_workers,
        notes=(
            "CLI smoke/small-batch run. Screenshot evidence is the rendered "
            "visual anchor; HTML is preserved as support evidence."
        ),
        target_room_title=args.target_room_title,
        study_design=StudyDesignMetadata(
            study_phase=args.study_phase,
            time_window_label=args.time_window_label,
            longitudinal_anchor_experiment_id=args.longitudinal_anchor_experiment_id,
            dynamic_trigger=args.dynamic_trigger,
        ),
    )


def _parse_countries(raw: str) -> list[str]:
    countries = [part.strip().upper() for part in raw.split(",") if part.strip()]
    if not countries:
        raise ValueError("at least one country is required")
    return countries


def _parse_geo_targets(args: argparse.Namespace) -> list[GeoTarget]:
    if not args.us_zip_targets:
        return []

    targets: list[GeoTarget] = []
    for part in args.us_zip_targets.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        pieces = cleaned.split(":", 1)
        postal_code = pieces[0].strip()
        label = pieces[1].strip() if len(pieces) > 1 else postal_code
        if not postal_code:
            raise ValueError("empty ZIP target is not allowed")
        targets.append(
            GeoTarget(
                country="US",
                postal_code=postal_code,
                region_label=label,
                audit_group_key=f"US_{postal_code}_{label}",
            )
        )
    if not targets:
        raise ValueError("--us-zip-targets did not contain any usable ZIP targets")
    return targets


def _countries_from_geo_targets(targets: list[GeoTarget]) -> list[str]:
    countries: list[str] = []
    for target in targets:
        if target.country not in countries:
            countries.append(target.country)
    return countries


def _default_experiment_id(smoke_test: bool) -> str:
    prefix = "smoke" if smoke_test else "audit"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}"


def _default_target_url() -> str:
    checkin = date.today() + timedelta(days=45)
    checkout = checkin + timedelta(days=1)
    return strip_forced_currency_params(
        "https://www.booking.com/searchresults.html"
        "?ss=Paris"
        "&dest_type=city"
        "&lang=en-gb"
        "&group_adults=2"
        "&no_rooms=1"
        "&group_children=0"
        f"&checkin={checkin.isoformat()}"
        f"&checkout={checkout.isoformat()}"
    )


def _assert_runtime_ready(settings: Settings) -> None:
    has_api_key = bool(settings.brightdata_api_key)
    has_proxy_credentials = bool(
        settings.brightdata_username and settings.brightdata_password
    )
    if not has_api_key and not has_proxy_credentials:
        raise RuntimeError(
            "Bright Data credentials are required in .env. Set either "
            "BRIGHTDATA_API_KEY or BRIGHTDATA_USERNAME/BRIGHTDATA_PASSWORD."
        )


async def _geo_preflight(
    unlocker: UnlockerClient,
    evidence_manager: EvidenceManager,
    config: ExperimentConfig,
    preflight_url: str = DEFAULT_GEO_PREFLIGHT_URL,
) -> list[dict[str, Any]]:
    """Verify regional network adapters before collecting Booking evidence."""

    headers = build_headers(config.fingerprint_profile)
    results: list[dict[str, Any]] = []
    mismatches: list[str] = []

    for geo_target in config.geo_targets:
        country = geo_target.country
        fetch_kwargs = {
            "url": preflight_url,
            "canonical_headers": headers,
            "country": country,
        }
        if geo_target.postal_code:
            fetch_kwargs["postal_code"] = geo_target.postal_code
        result = await unlocker.fetch(**fetch_kwargs)
        record = _parse_geo_preflight_result(
            country,
            result,
            preflight_url=preflight_url,
            expected_postal_code=geo_target.postal_code,
            target_region=geo_target.region_label,
            audit_group_key=geo_target.audit_group_key,
        )
        evidence_manager.append_audit_event(
            "geo_preflight_result",
            {
                "experiment_id": config.experiment_id,
                **record,
            },
        )
        results.append(record)

        observed = str(record.get("observed_country") or "").upper()
        expected = str(record["expected_country"]).upper()
        if observed != expected:
            mismatches.append(f"{expected}->{observed or 'UNKNOWN'}")

    if mismatches:
        evidence_manager.append_audit_event(
            "geo_preflight_failed",
            {
                "experiment_id": config.experiment_id,
                "mismatches": mismatches,
                "preflight_url": preflight_url,
            },
        )
        raise RuntimeError(
            "Regional network preflight failed; refusing to label contaminated "
            f"samples as clean evidence. Mismatches: {', '.join(mismatches)}"
        )

    evidence_manager.append_audit_event(
        "geo_preflight_passed",
        {
            "experiment_id": config.experiment_id,
            "countries": config.countries,
            "geo_targets": [
                target.model_dump(mode="json") for target in config.geo_targets
            ],
            "preflight_url": preflight_url,
        },
    )
    return results


def _parse_geo_preflight_result(
    expected_country: str,
    result: FetchResult,
    *,
    preflight_url: str | None = None,
    expected_postal_code: str | None = None,
    target_region: str | None = None,
    audit_group_key: str | None = None,
) -> dict[str, Any]:
    body = result.html.decode("utf-8", errors="replace")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = {}

    geo = payload.get("geo") if isinstance(payload, dict) else {}
    if not isinstance(geo, dict):
        geo = {}

    observed_country = payload.get("country") if isinstance(payload, dict) else None
    observed_postal_code = (
        payload.get("zip")
        or payload.get("postal_code")
        or payload.get("postal")
        if isinstance(payload, dict)
        else None
    )
    observed_normalized = str(observed_country).upper() if observed_country else None
    expected_normalized = expected_country.upper()
    return {
        "expected_country": expected_normalized,
        "observed_country": observed_normalized,
        "expected_postal_code": expected_postal_code,
        "observed_postal_code": str(observed_postal_code) if observed_postal_code else None,
        "target_region": target_region,
        "audit_group_key": audit_group_key,
        "ip": payload.get("ip") if isinstance(payload, dict) else None,
        "city": geo.get("city"),
        "region": geo.get("region"),
        "timezone": geo.get("tz"),
        "http_status_code": result.status_code,
        "response_time_ms": result.response_time_ms,
        "preflight_url": preflight_url,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "passed": observed_normalized == expected_normalized,
        "response_sha256": hashlib.sha256(result.html).hexdigest(),
    }


async def _bounded_graph_shutdown(
    coordinator: Coordinator,
    timeout_seconds: float,
) -> None:
    tasks = list(getattr(coordinator, "_background_tasks", set()) or [])
    if not tasks:
        return
    if timeout_seconds <= 0:
        logger.info("Skipping Neo4j background wait by request")
        return

    try:
        await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        logger.warning(
            "Neo4j background ingest exceeded %.1fs shutdown wait; "
            "capture/report artifacts are already persisted.",
            timeout_seconds,
        )


def _verify_manifest(
    manifest_path: Path | None,
    expected_manifest_sha256: str | None,
) -> dict[str, Any]:
    if manifest_path is None:
        return {"manifest_present": False, "mismatches": ["missing manifest path"]}

    path = Path(manifest_path)
    if not path.exists():
        return {"manifest_present": False, "mismatches": [f"missing {path}"]}

    actual_manifest_sha256 = _sha256_path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    captures = data.get("captures", [])

    mismatches: list[str] = []
    if expected_manifest_sha256 and actual_manifest_sha256 != expected_manifest_sha256:
        mismatches.append("manifest_sha256")

    html_ok = 0
    screenshot_ok = 0
    price_integrity_ok = 0
    clean_evidence = 0
    structural_hashes_by_country: dict[str, set[str]] = {}
    jitter_values: list[int] = []

    for capture in captures:
        capture_id = capture.get("capture_id", "<unknown>")
        country = str(capture.get("country", "")).upper()
        composite = (capture.get("dom_subtree_hashes") or {}).get("composite")
        if composite:
            structural_hashes_by_country.setdefault(country, set()).add(composite)
        jitter = capture.get("dispatch_jitter_ms")
        if isinstance(jitter, int):
            jitter_values.append(jitter)

        if _artifact_hash_matches(capture.get("html_path"), capture.get("html_sha256")):
            html_ok += 1
        else:
            mismatches.append(f"{capture_id}:html")

        screenshot_expected = capture.get("screenshot_sha256")
        if _artifact_hash_matches(capture.get("screenshot_path"), screenshot_expected):
            screenshot_ok += 1
        elif screenshot_expected:
            mismatches.append(f"{capture_id}:screenshot")

        if capture.get("clean_evidence"):
            clean_evidence += 1

    for observation in data.get("observations", []):
        price_integrity = observation.get("price_integrity") or {}
        expected_price_hash = price_integrity.get("price_integrity_hash")
        hash_inputs = price_integrity.get("hash_inputs")
        if (
            expected_price_hash
            and isinstance(hash_inputs, dict)
            and _sha256_json(hash_inputs) == str(expected_price_hash).lower()
        ):
            price_integrity_ok += 1
        else:
            observation_id = (
                observation.get("extraction_id")
                or observation.get("observation_id")
                or "<unknown>"
            )
            mismatches.append(f"{observation_id}:price_integrity")

    return {
        "manifest_present": True,
        "manifest_hash_ok": actual_manifest_sha256 == expected_manifest_sha256,
        "manifest_sha256_actual": actual_manifest_sha256,
        "captures_count": len(captures),
        "html_hash_ok_count": html_ok,
        "screenshot_hash_ok_count": screenshot_ok,
        "price_integrity_hash_ok_count": price_integrity_ok,
        "clean_evidence_count": clean_evidence,
        "failed_or_unverified_count": len(captures) - clean_evidence,
        "jitter_recorded_count": len(jitter_values),
        "dispatch_jitter_ms_values": jitter_values,
        "unique_structural_hashes_by_country": {
            country: len(values)
            for country, values in sorted(structural_hashes_by_country.items())
        },
        "mismatches": mismatches,
    }


def _artifact_hash_matches(path_value: Any, expected_sha256: Any) -> bool:
    if not path_value or not expected_sha256:
        return False
    path = Path(str(path_value))
    if not path.exists() or not path.is_file():
        return False
    return _sha256_path(path) == str(expected_sha256).lower()


def _sha256_json(payload: dict[str, Any]) -> str:
    data = json.dumps(
        payload,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    result = asyncio.run(run_cli(args))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
