"""Tests for statistical test layer."""

from __future__ import annotations

import math

import pytest

from shadowbuyer.stats.tests import (
    mann_whitney_u,
    welch_t_test,
    run_tests,
)


def test_welch_t_identical_groups_nan_or_zero():
    a = [100.0] * 10
    b = [100.0] * 10
    t, p = welch_t_test(a, b)
    # Identical groups: t=0 or nan
    assert math.isnan(t) or t == pytest.approx(0.0, abs=1e-9)


def test_mann_whitney_u_different_groups():
    a = [100.0, 110.0, 120.0, 130.0, 140.0]
    b = [200.0, 210.0, 220.0, 230.0, 240.0]
    u, p = mann_whitney_u(a, b)
    assert u == pytest.approx(0.0, abs=1.0)


def test_run_tests_two_groups():
    groups = {
        "CN": [100.0, 102.0, 98.0, 101.0, 99.0],
        "US": [150.0, 152.0, 148.0, 151.0, 149.0],
    }
    results = run_tests(groups)
    test_names = [r["test_name"] for r in results]
    assert "mann_whitney_u" in test_names


def test_run_tests_always_includes_nonparametric():
    groups = {
        "CN": [100.0] * 3,
        "US": [200.0] * 3,
    }
    results = run_tests(groups)
    assert any(r["test_name"] == "mann_whitney_u" for r in results)


def test_run_tests_fewer_than_2_groups_returns_empty():
    results = run_tests({"CN": [100.0, 101.0]})
    assert results == []
