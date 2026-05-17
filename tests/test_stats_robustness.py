"""Robustness checks for skewed, tied, non-normal price data."""

from __future__ import annotations

from shadowbuyer.stats.tests import kruskal_wallis, normality_decision, run_tests


def test_skewed_tied_two_group_data_selects_mann_whitney():
    groups = {
        "CN": [100.0, 100.0, 100.0, 500.0],
        "US": [100.0, 100.0, 120.0, 130.0],
    }

    assert normality_decision(groups["CN"]).ok is False

    results = run_tests(groups)
    names = [r["test_name"] for r in results]

    assert names == ["mann_whitney_u"]
    assert results[0]["p_value"] == results[0]["p_value"]
    assert "non_parametric_selected=True" in results[0]["note"]


def test_skewed_tied_multi_group_data_selects_kruskal_wallis():
    groups = {
        "CN": [100.0, 100.0, 100.0, 500.0],
        "US": [100.0, 100.0, 120.0, 130.0],
        "DE": [90.0, 95.0, 100.0, 105.0],
    }

    results = run_tests(groups)
    names = [r["test_name"] for r in results]

    assert names == ["kruskal_wallis"]
    assert results[0]["p_value"] == results[0]["p_value"]
    assert "non_parametric_selected=True" in results[0]["note"]


def test_kruskal_handles_all_ties_without_crashing():
    h, p = kruskal_wallis([100.0, 100.0], [100.0, 100.0], [100.0, 100.0])

    assert h == 0.0
    assert p == 1.0
