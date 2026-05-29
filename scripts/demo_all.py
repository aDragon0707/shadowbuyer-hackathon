"""Judge-facing one-command demo runner.

The default path is intentionally replay-first and secret-safe. Live Booking
capture is opt-in because public pages are volatile and one-shot live samples
must not replace the stable replay evidence package.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"


@dataclass(frozen=True)
class DemoStep:
    """One command shown and optionally executed during the judge demo."""

    label: str
    command: list[str]


def build_demo_steps(*, include_live: bool = False) -> list[DemoStep]:
    """Return the safe demo command plan.

    The default plan avoids live capture. It proves readiness and replays the
    stable SG/US 20/20 clean evidence package.
    """

    python = sys.executable
    steps = [
        DemoStep("Bright Data readiness check", [python, "scripts/check_brightdata_env.py"]),
        DemoStep("Screenshot AI readiness check", [python, "scripts/check_ai_review_env.py"]),
        DemoStep("Offline replay evidence package", [python, "scripts/replay_demo.py"]),
    ]
    if include_live:
        steps.append(
            DemoStep(
                "Optional single-sample four-country live probe",
                [
                    python,
                    "scripts/run_live_audit.py",
                    "--countries",
                    "US,SG,GB,DE",
                    "--repetitions",
                    "1",
                    "--max-workers",
                    "4",
                    "--sampling-window-seconds",
                    "240",
                    "--disable-neo4j",
                ],
            )
        )
    return steps


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC_ROOT)
    return env


def run_steps(steps: list[DemoStep], *, dry_run: bool = False) -> int:
    print("ShadowBuyer Demo Runner")
    print("======================")
    print(f"Repo: {REPO_ROOT}")
    print("Default story: SG/US replay is the main evidence; live four-country probe is optional.\n")

    for index, step in enumerate(steps, start=1):
        printable = " ".join(step.command)
        print(f"[{index}/{len(steps)}] {step.label}")
        print(f"$ {printable}")
        if dry_run:
            print("dry-run: skipped\n")
            continue
        completed = subprocess.run(step.command, cwd=REPO_ROOT, env=_env(), check=False)
        if completed.returncode != 0:
            print(f"failed: exit {completed.returncode}")
            return completed.returncode
        print()

    print("Assets")
    print("------")
    print("demo/index.html")
    print("demo/shadowbuyer-cover.png")
    print("demo/ShadowBuyer_Hackathon_Deck.pptx")
    print("docs/VIDEO_SCRIPT.md")
    print("docs/JUDGE_FAQ.md")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the ShadowBuyer judge demo sequence.")
    parser.add_argument(
        "--include-live",
        action="store_true",
        help="Also run the optional single-sample four-country live probe.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands and assets without running them.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    raise SystemExit(run_steps(build_demo_steps(include_live=args.include_live), dry_run=args.dry_run))


if __name__ == "__main__":
    main()
