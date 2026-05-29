"""Tests for the final submission safety checker."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "final_submission_check.py"
    spec = importlib.util.spec_from_file_location("final_submission_check", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_required_asset_check_flags_missing_and_empty_files(tmp_path: Path) -> None:
    module = _load_module()
    (tmp_path / "present.txt").write_text("ready\n", encoding="utf-8")
    (tmp_path / "empty.txt").write_text("", encoding="utf-8")

    issues = module.check_required_assets(tmp_path, ["present.txt", "missing.txt", "empty.txt"])

    messages = [issue.message for issue in issues]
    assert "missing required asset: missing.txt" in messages
    assert "empty required asset: empty.txt" in messages
    assert not any("present.txt" in message for message in messages)


def test_risk_scan_flags_current_overclaims_but_allows_boundaries(tmp_path: Path) -> None:
    module = _load_module()
    public_doc = tmp_path / "README.md"
    public_doc.write_text(
        "\n".join(
            [
                "This is not a platform-wide conclusion.",
                "Do not say lawsuit-ready proof.",
                "This is not just a demo; it is lawsuit-ready proof.",
                "Current verification: 95 passed, 2 warnings.",
                "Current verification: 97 passed, 2 warnings.",
                "This is a lawsuit-ready evidence package.",
                "The four-country probe is statistically significant four-country proof.",
            ]
        ),
        encoding="utf-8",
    )
    live_doc = tmp_path / "VIDEO_SCRIPT.md"
    live_doc.write_text("Run python scripts/demo_all.py --include-live in the final recording.\n", encoding="utf-8")

    issues = module.scan_claim_risks([public_doc, live_doc], tmp_path)

    messages = [issue.message for issue in issues]
    assert any("lawsuit-ready evidence package" in message for message in messages)
    assert any("not just a demo" in message for message in messages)
    assert any("--include-live" in message for message in messages)
    assert any("statistically significant four-country proof" in message for message in messages)
    assert any("95 passed" in message for message in messages)
    assert any("97 passed" in message for message in messages)
    assert not any("not a platform-wide conclusion" in message for message in messages)
    assert not any("Do not say lawsuit-ready proof" in message for message in messages)


def test_document_path_collection_excludes_env_artifacts_and_archives(tmp_path: Path) -> None:
    module = _load_module()
    for path in [
        "README.md",
        "AGENTS.md",
        ".env",
        "artifacts/report.md",
        "docs/archive/old.md",
        "demo/archive/old.html",
        "docs/VIDEO_SCRIPT.md",
        "docs/TASK_BOARD.md",
        "demo/index.html",
    ]:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("content\n", encoding="utf-8")

    paths = {path.relative_to(tmp_path).as_posix() for path in module.collect_public_doc_paths(tmp_path)}

    assert "README.md" in paths
    assert "AGENTS.md" in paths
    assert "docs/VIDEO_SCRIPT.md" in paths
    assert "docs/TASK_BOARD.md" in paths
    assert "demo/index.html" in paths
    assert ".env" not in paths
    assert "artifacts/report.md" not in paths
    assert "docs/archive/old.md" not in paths
    assert "demo/archive/old.html" not in paths


def test_safe_demo_commands_do_not_include_live_capture() -> None:
    module = _load_module()

    commands = module.safe_demo_commands()
    flattened = " ".join(" ".join(command) for command in commands)

    assert "scripts/demo_all.py" in flattened
    assert "--include-live" not in flattened
    assert "run_live_audit.py" not in flattened
    assert "-m shadowbuyer.main" not in flattened
