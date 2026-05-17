"""Run the live Cross-Ocean Plaza audit.

Target: The Plaza, New York
Dates: 2026-06-15 to 2026-06-17
Groups: Singapore exit vs. US New York exit
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from shadowbuyer.agents.audit_reviewer import AuditReviewer
from shadowbuyer.agents.coordinator import Coordinator
from shadowbuyer.agents.extraction_reviewer import ExtractionReviewer
from shadowbuyer.agents.worker import Worker
from shadowbuyer.config import get_settings
from shadowbuyer.models.capture import RawCapture
from shadowbuyer.models.experiment import ExperimentPlan, JitterPolicy, ScreenshotPolicy
from shadowbuyer.net.headers import DEFAULT_FINGERPRINT
from shadowbuyer.net.diagnostics import log_baseline_latency
from shadowbuyer.net.unlocker import UnlockerClient, clear_python_proxy_env


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_plaza_audit")


RAW_PLAZA_URL = (
    "https://www.booking.com/hotel/us/the-plaza.zh-cn.html?"
    "aid=2311236&"
    "label=en-row-booking-desktop-v0aqgtf3mjWbjFaAWHbxPAS652796017659%3Apl%3Ata%3Ap1%3Ap2%3Aac%3Aap%3Aneg%3Afi%3Atikwd-65526620%3Alp2702%3Ali%3Adec%3Adm&"
    "sid=acf8640d89118280961f1af9ab8c3b50&"
    "all_sr_blocks=5895802_392172982_2_42_0&"
    "checkin=2026-06-15&"
    "checkout=2026-06-17&"
    "dest_id=58958&"
    "dest_type=hotel&"
    "dist=0&"
    "group_adults=2&"
    "group_children=0&"
    "hapos=1&"
    "highlighted_blocks=5895802_392172982_2_42_0&"
    "hpos=1&"
    "matching_block_id=5895802_392172982_2_42_0&"
    "no_rooms=1&"
    "req_adults=2&"
    "req_children=0&"
    "room1=A%2CA&"
    "sb_price_type=total&"
    "sr_order=popularity&"
    "sr_pri_blocks=5895802_392172982_2_42_0__473470&"
    "srepoch=1777180685&"
    "srpvid=9a3a252c6c5c013f&"
    "type=total&"
    "ucfs=1&"
)

SAFE_QUERY_KEYS = {
    "checkin",
    "checkout",
    "dest_id",
    "dest_type",
    "group_adults",
    "no_rooms",
    "req_adults",
}

TRACKING_OR_SESSION_KEYS = {
    "aid",
    "label",
    "sid",
    "srepoch",
    "srpvid",
    "sr_pri_blocks",
    "all_sr_blocks",
    "dist",
    "hapos",
    "highlighted_blocks",
    "hpos",
    "matching_block_id",
    "room1",
    "sb_price_type",
    "sr_order",
    "type",
    "ucfs",
}

COUNTRIES = ["sg", "us-ny"]
REPETITIONS_PER_GROUP = 10
SAMPLING_WINDOW_SECONDS = 300
JITTER_MIN_MS = 50
JITTER_MAX_MS = 200
CONNECT_TIMEOUT_SECONDS = 90
TOTAL_TIMEOUT_SECONDS = 120


def sanitize_booking_url(raw_url: str) -> str:
    """Strip session/tracking params, retaining only semantic experiment inputs."""
    split = urlsplit(raw_url)
    query_pairs = parse_qsl(split.query, keep_blank_values=False)
    safe_pairs = [(key, value) for key, value in query_pairs if key in SAFE_QUERY_KEYS]
    safe_query = urlencode(safe_pairs, doseq=True)
    sanitized = urlunsplit((split.scheme, split.netloc, split.path, safe_query, ""))

    sanitized_keys = {key for key, _ in parse_qsl(urlsplit(sanitized).query)}
    leaked = sanitized_keys & TRACKING_OR_SESSION_KEYS
    if leaked:
        raise ValueError(f"sanitized URL leaked tracking/session params: {sorted(leaked)}")
    missing = SAFE_QUERY_KEYS - sanitized_keys
    if missing:
        raise ValueError(f"sanitized URL is missing required semantic params: {sorted(missing)}")
    return sanitized


class PlazaAuditCoordinator(Coordinator):
    """Coordinator variant that enforces the 50-200ms jitter floor for this audit."""

    async def _dispatch(
        self,
        tasks: list[Any],
        plan: ExperimentPlan,
    ) -> list[RawCapture]:
        semaphore = asyncio.Semaphore(len(self._workers))
        worker_cycle = self._workers * ((len(tasks) // len(self._workers)) + 1)

        async def run_one(task: Any, worker: Worker) -> RawCapture:
            async with semaphore:
                if plan.jitter_policy.enabled:
                    jitter_ms = random.randint(JITTER_MIN_MS, JITTER_MAX_MS)
                    task.request_context.jitter_disclosed_ms = jitter_ms
                    await asyncio.sleep(jitter_ms / 1000)
                return await worker.run(task)

        task_handles = [
            asyncio.create_task(run_one(task, worker_cycle[index]))
            for index, task in enumerate(tasks)
        ]

        done, pending = await asyncio.wait(
            task_handles,
            timeout=plan.sampling_window_seconds,
        )
        if pending:
            logger.warning(
                "Sampling window %ds exceeded; cancelling %d incomplete task(s)",
                plan.sampling_window_seconds,
                len(pending),
            )
            for task_handle in pending:
                task_handle.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

        results = []
        for task_handle in done:
            try:
                results.append(task_handle.result())
            except Exception as exc:
                results.append(exc)

        captures: list[RawCapture] = []
        for result in results:
            if isinstance(result, RawCapture):
                captures.append(result)
            else:
                logger.error("Worker raised exception: %s", result)
        return captures


def build_plan() -> ExperimentPlan:
    sanitized_url = sanitize_booking_url(RAW_PLAZA_URL)
    experiment_id = f"plaza-cross-ocean-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    return ExperimentPlan(
        experiment_id=experiment_id,
        target_url_template=sanitized_url,
        countries=COUNTRIES,
        repetitions_per_country=REPETITIONS_PER_GROUP,
        sampling_window_seconds=SAMPLING_WINDOW_SECONDS,
        fingerprint_profile=DEFAULT_FINGERPRINT,
        jitter_policy=JitterPolicy(enabled=True, max_ms=JITTER_MAX_MS),
        screenshot_policy=ScreenshotPolicy(required=True, full_page=True),
        notes=(
            "The Plaza NYC cross-ocean audit, 2026-06-15 to 2026-06-17. "
            "Expected SG total around 4480 USD vs. US-NY total around 4734.70 USD."
        ),
    )


def statistical_summary(report: Any) -> dict[str, Any]:
    return {
        "experiment_id": report.experiment_id,
        "countries": report.countries,
        "labels": [label.value if hasattr(label, "value") else str(label) for label in report.labels],
        "aggregates": [
            {
                "country": aggregate.country,
                "n_success": aggregate.n_success,
                "n_failed": aggregate.n_failed,
                "mean_price": aggregate.mean_price,
                "median_price": aggregate.median_price,
                "std_price": aggregate.std_price,
                "price_amounts": aggregate.price_amounts,
            }
            for aggregate in report.aggregates
        ],
        "stat_tests": [
            {
                "test_name": test.test_name,
                "statistic": test.statistic,
                "p_value": test.p_value,
                "significant": test.significant,
                "note": test.note,
            }
            for test in report.stat_tests
        ],
        "non_parametric_engine_expected": "mann_whitney_u",
        "manifest_path": str(report.evidence_manifest_path) if report.evidence_manifest_path else None,
    }


async def run_plaza_audit() -> Any:
    cfg = get_settings()
    plan = build_plan()
    sanitized_url = sanitize_booking_url(RAW_PLAZA_URL)
    cleared = clear_python_proxy_env()
    if cleared:
        logger.warning("Cleared Python proxy env for TUN-only routing: %s", ", ".join(cleared))

    logger.info("Sanitized Plaza URL: %s", sanitized_url)
    logger.info("Experiment ID: %s", plan.experiment_id)
    logger.info("Countries: %s | repetitions=%d", plan.countries, plan.repetitions_per_country)
    await log_baseline_latency()

    screenshot_dir = cfg.artifacts_root / "screenshots"
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    async with UnlockerClient(
        timeout_seconds=CONNECT_TIMEOUT_SECONDS,
        total_timeout_seconds=TOTAL_TIMEOUT_SECONDS,
        trust_env=False,
    ) as unlocker:
        workers = [
            Worker(
                worker_id=f"plaza-worker-{index}",
                unlocker=unlocker,
                screenshot_dir=screenshot_dir,
                renderer_timeout_ms=max(cfg.renderer_timeout_ms, CONNECT_TIMEOUT_SECONDS * 1000),
            )
            for index in range(3)
        ]

        coordinator = PlazaAuditCoordinator(
            coordinator_id="plaza-coordinator",
            workers=workers,
            extraction_reviewer=ExtractionReviewer(
                reviewer_id="plaza-extraction-reviewer",
                llm_model=cfg.llm_model,
                llm_api_key=cfg.anthropic_api_key,
            ),
            audit_reviewer=AuditReviewer(reviewer_id="plaza-audit-reviewer"),
            artifacts_root=cfg.artifacts_root,
            audit_log_path=cfg.audit_log_path,
        )

        if hasattr(coordinator, "run_experiment"):
            report = await coordinator.run_experiment(plan)  # type: ignore[attr-defined]
        else:
            report = await coordinator.run(plan)

    summary = statistical_summary(report)
    print("StatisticalSummary")
    print(json.dumps(summary, indent=2, default=str))

    manifest_path = Path(summary["manifest_path"]).resolve() if summary["manifest_path"] else None
    if manifest_path is None:
        raise RuntimeError("Coordinator did not return a manifest path")

    print(f"manifest.json: {manifest_path}")
    return report


def main() -> None:
    asyncio.run(run_plaza_audit())


if __name__ == "__main__":
    main()
