"""Tests for the judge-facing demo runner."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_demo_all_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "demo_all.py"
    spec = importlib.util.spec_from_file_location("demo_all", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_demo_all_default_plan_uses_replay_not_live_capture() -> None:
    module = _load_demo_all_module()

    steps = module.build_demo_steps(include_live=False)
    commands = [" ".join(step.command) for step in steps]

    assert any("check_brightdata_env.py" in command for command in commands)
    assert any("check_ai_review_env.py" in command for command in commands)
    assert any("replay_demo.py" in command for command in commands)
    assert not any("run_live_audit.py" in command for command in commands)


def test_demo_all_live_plan_uses_repo_local_wrapper() -> None:
    module = _load_demo_all_module()

    steps = module.build_demo_steps(include_live=True)
    commands = [" ".join(step.command) for step in steps]

    assert any("run_live_audit.py" in command for command in commands)
    assert not any("-m shadowbuyer.main" in command for command in commands)
