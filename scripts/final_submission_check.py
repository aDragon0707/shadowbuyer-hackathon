"""Secret-safe final submission checker for the ShadowBuyer hackathon package."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_ASSETS = [
    "README.md",
    "AGENTS.md",
    "demo/index.html",
    "demo/shadowbuyer-cover.png",
    "demo/shadowbuyer-demo-check.png",
    "demo/ShadowBuyer_Hackathon_Deck.pptx",
    "docs/VIDEO_SCRIPT.md",
    "docs/JUDGE_FAQ.md",
    "docs/SUBMISSION_ASSETS.md",
    "scripts/demo_all.py",
    "scripts/replay_demo.py",
    "scripts/run_live_audit.py",
]

PUBLIC_DOCS = [
    "README.md",
    "AGENTS.md",
    "docs/VIDEO_SCRIPT.md",
    "docs/JUDGE_FAQ.md",
    "docs/SUBMISSION_ASSETS.md",
    "docs/TASK_BOARD.md",
    "demo/index.html",
]

RISK_PATTERN = re.compile(
    r"91 tests|91 passed|93 passed|95 passed|97 passed|python -m shadowbuyer\.main|"
    r"statistically significant four|lawsuit-ready|all countries|"
    r"platform-wide conclusion|--include-live|run_live_audit\.py",
    re.IGNORECASE,
)

BOUNDARY_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bdo not\b",
        r"\bdon't\b",
        r"\bdoes not claim\b",
        r"\bmust not\b",
        r"\bshould not\b",
        r"\bnot a (?:legal|statistical|platform-wide)",
        r"\bnot an? .*conclusion\b",
        r"\bno (?:legal|platform-wide|statistical)",
        r"\bwithout (?:claiming|mixing|triggering|running)",
        r"\bonly when\b",
        r"\boptional live rerun\b",
        r"\bavoid it\b",
        r"不要",
        r"不声称",
        r"不能",
        r"不是.*结论",
    )
)

LIVE_COMMAND_PATTERN = re.compile(r"--include-live|run_live_audit\.py", re.IGNORECASE)
LIVE_CONTEXT_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"optional live",
        r"only when",
        r"avoid it",
        r"smoke audit",
        r"live smoke",
        r"repo-local",
        r"single-sample",
        r"multi-country audit",
        r"four-country",
        r"四国",
        r"可选",
        r"不建议",
    )
)


@dataclass(frozen=True)
class CheckIssue:
    """One actionable submission-readiness issue."""

    path: str
    message: str


def check_required_assets(root: Path, required_assets: list[str] | None = None) -> list[CheckIssue]:
    """Check that required judge-facing assets exist and are non-empty."""

    issues: list[CheckIssue] = []
    for relative in required_assets or REQUIRED_ASSETS:
        path = root / relative
        if not path.exists():
            issues.append(CheckIssue(relative, f"missing required asset: {relative}"))
            continue
        if path.is_file() and path.stat().st_size == 0:
            issues.append(CheckIssue(relative, f"empty required asset: {relative}"))
    return issues


def collect_public_doc_paths(root: Path) -> list[Path]:
    """Return public-facing docs to scan without touching secrets or archives."""

    candidates: list[Path] = []
    for relative in PUBLIC_DOCS:
        path = root / relative
        if path.exists():
            candidates.append(path)

    return sorted(set(candidates))


def _is_claim_boundary_line(line: str) -> bool:
    return any(pattern.search(line) for pattern in BOUNDARY_PATTERNS)


def _is_live_context_allowed(context: str) -> bool:
    return any(pattern.search(context) for pattern in LIVE_CONTEXT_PATTERNS)


def scan_claim_risks(paths: list[Path], root: Path) -> list[CheckIssue]:
    """Scan current public docs for stale status or overclaiming language."""

    issues: list[CheckIssue] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        relative = path.relative_to(root).as_posix()
        for index, line in enumerate(lines):
            if not RISK_PATTERN.search(line):
                continue
            if LIVE_COMMAND_PATTERN.search(line):
                context = "\n".join(lines[max(0, index - 3) : min(len(lines), index + 4)])
                if _is_live_context_allowed(context):
                    continue
            elif _is_claim_boundary_line(line):
                continue
            excerpt = line.strip()
            issues.append(CheckIssue(relative, f"{relative}:{index + 1}: risky claim wording: {excerpt}"))
    return issues


def safe_demo_commands() -> list[list[str]]:
    """Return the recommended recording commands without live capture."""

    return [[sys.executable, "scripts/demo_all.py"]]


def run_final_check(root: Path) -> list[CheckIssue]:
    """Run all secret-safe final submission checks."""

    issues = check_required_assets(root)
    issues.extend(scan_claim_risks(collect_public_doc_paths(root), root))
    return issues


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run secret-safe final submission checks.")
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="Repository root. Defaults to the parent of this script directory.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    root = args.root.resolve()
    issues = run_final_check(root)

    print("ShadowBuyer Final Submission Check")
    print("==================================")
    print(f"Repo: {root}")
    print("Secret policy: does not read .env, artifacts, docs/archive, or demo/archive.")
    print("Live policy: does not run --include-live or run_live_audit.py.\n")

    if issues:
        print("Issues")
        print("------")
        for issue in issues:
            print(f"- {issue.message}")
        raise SystemExit(1)

    print("OK: required assets present and current public docs pass claim-boundary scan.\n")
    print("Recording command")
    print("-----------------")
    for command in safe_demo_commands():
        print("$ " + " ".join(command))
    raise SystemExit(0)


if __name__ == "__main__":
    main()
