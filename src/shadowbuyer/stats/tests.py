"""Statistical tests for bounded regional price comparisons."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from shadowbuyer.models.report import StatTestResult


MIN_NORMALITY_N = 8
DEFAULT_ALPHA = 0.05


@dataclass(frozen=True)
class NormalityDecision:
    """Decision from a normality gate for one sample group."""

    ok: bool
    reason: str
    p_value: float | None = None


def _clean(xs: Sequence[float]) -> list[float]:
    """Return finite normalized USD values; missing evidence is excluded upstream."""

    return [float(x) for x in xs if x is not None and math.isfinite(float(x))]


def _result(test_name: str, statistic: float, p_value: float, alpha: float, note: str) -> dict:
    """Build a serializable statistical result dictionary."""

    return {
        "test_name": test_name,
        "statistic": statistic,
        "p_value": p_value,
        "significant": p_value < alpha if not math.isnan(p_value) else False,
        "note": note,
    }


def normality_decision(xs: Sequence[float], min_n: int = MIN_NORMALITY_N) -> NormalityDecision:
    """Return whether parametric tests are acceptable for one sample group."""

    vals = _clean(xs)
    if len(vals) < min_n:
        return NormalityDecision(False, f"n={len(vals)} below normality gate {min_n}")
    if len(set(vals)) < 3:
        return NormalityDecision(False, "fewer than three unique values; ties/constant group")

    from scipy import stats as scipy_stats

    _, p_value = scipy_stats.shapiro(vals)
    if math.isnan(float(p_value)):
        return NormalityDecision(False, "Shapiro-Wilk returned NaN", None)
    return NormalityDecision(
        ok=bool(p_value >= DEFAULT_ALPHA),
        reason="Shapiro-Wilk normality gate",
        p_value=float(p_value),
    )


def welch_t_test(a: Sequence[float], b: Sequence[float]) -> tuple[float, float]:
    """Run Welch's t-test over normalized_usd_price arrays."""

    a_vals, b_vals = _clean(a), _clean(b)
    if len(a_vals) < 2 or len(b_vals) < 2:
        return float("nan"), float("nan")

    from scipy import stats as scipy_stats

    t_statistic, p_value = scipy_stats.ttest_ind(a_vals, b_vals, equal_var=False)
    return float(t_statistic), float(p_value)


def welch_t_result(
    region_a: Sequence[float],
    region_b: Sequence[float],
    alpha: float = DEFAULT_ALPHA,
) -> StatTestResult:
    """Run Welch's t-test and return the strict report model."""

    t_statistic, p_value = welch_t_test(region_a, region_b)
    return StatTestResult(
        test_name="welch_t",
        statistic=t_statistic,
        p_value=p_value,
        significant=p_value < alpha if not math.isnan(p_value) else False,
        note=(
            "Welch two-sample t-test on normalized_usd_price; assumes "
            "approximately normal groups."
        ),
    )


def mann_whitney_u(a: Sequence[float], b: Sequence[float]) -> tuple[float, float]:
    """Run Mann-Whitney U over normalized_usd_price arrays."""

    a_vals, b_vals = _clean(a), _clean(b)
    if not a_vals or not b_vals:
        return float("nan"), float("nan")

    from scipy import stats as scipy_stats

    combined = a_vals + b_vals
    has_ties = len(set(combined)) < len(combined)
    method = "asymptotic" if has_ties else "auto"
    u_statistic, p_value = scipy_stats.mannwhitneyu(
        a_vals,
        b_vals,
        alternative="two-sided",
        method=method,
    )
    return float(u_statistic), float(p_value)


def mann_whitney_u_result(
    region_a: Sequence[float],
    region_b: Sequence[float],
    alpha: float = DEFAULT_ALPHA,
) -> StatTestResult:
    """Run Mann-Whitney U and return the strict report model."""

    u_statistic, p_value = mann_whitney_u(region_a, region_b)
    return StatTestResult(
        test_name="mann_whitney_u",
        statistic=u_statistic,
        p_value=p_value,
        significant=p_value < alpha if not math.isnan(p_value) else False,
        note=(
            "Two-sided Mann-Whitney U on normalized_usd_price; primary path "
            "for weak assumptions."
        ),
    )


def mann_whitney_u_test(
    region_a: Sequence[float],
    region_b: Sequence[float],
    *,
    alpha: float = DEFAULT_ALPHA,
    group_a: str | None = None,
    group_b: str | None = None,
) -> dict:
    """Run the primary two-country non-parametric comparison.

    Returns the same serializable shape consumed by StatTestResult so reviewer
    code can preserve the exact test result in report artifacts.
    """

    u_statistic, p_value = mann_whitney_u(region_a, region_b)
    if math.isnan(p_value):
        p_value = 1.0
    if math.isnan(u_statistic):
        u_statistic = 0.0

    if group_a and group_b:
        note = (
            f"groups={group_a},{group_b}; two-sided Mann-Whitney U; "
            "primary non-parametric inference path; values=normalized_usd_price."
        )
    else:
        note = (
            "Two-sided Mann-Whitney U; primary non-parametric inference path; "
            "values=normalized_usd_price."
        )

    return _result("mann_whitney_u", u_statistic, p_value, alpha, note)


def one_way_anova(*groups: Sequence[float]) -> tuple[float, float]:
    """Run one-way ANOVA and return (F_statistic, p_value)."""

    vals = [_clean(group) for group in groups]
    if len(vals) < 2 or any(len(group) < 2 for group in vals):
        return float("nan"), float("nan")

    from scipy import stats as scipy_stats

    f_statistic, p_value = scipy_stats.f_oneway(*vals)
    return float(f_statistic), float(p_value)


def kruskal_wallis(*groups: Sequence[float]) -> tuple[float, float]:
    """Run Kruskal-Wallis H and return (h_statistic, p_value)."""

    vals = [_clean(group) for group in groups]
    if len(vals) < 2 or any(not group for group in vals):
        return float("nan"), float("nan")

    all_values = [value for group in vals for value in group]
    if len(set(all_values)) < 2:
        return 0.0, 1.0

    from scipy import stats as scipy_stats

    h_statistic, p_value = scipy_stats.kruskal(*vals, nan_policy="omit")
    return float(h_statistic), float(p_value)


def run_tests(
    groups: dict[str, list[float]],
    alpha: float = DEFAULT_ALPHA,
) -> list[dict]:
    """Run parametric and non-parametric tests over normalized USD price groups."""

    # CEO 学习点：统计层不关心 HTML、截图或网络，只消费“每组价格数组”。
    # 它先判断能不能用参数检验；假设弱时仍保留非参数检验作为主路径。
    keys = [key for key, vals in groups.items() if _clean(vals)]
    if len(keys) < 2:
        return []

    vals = [_clean(groups[key]) for key in keys]
    decisions = {key: normality_decision(groups[key]) for key in keys}
    all_normal = all(decision.ok for decision in decisions.values())
    normality_note = "; ".join(
        f"{key}: {decision.reason}"
        + (f" p={decision.p_value:.6g}" if decision.p_value is not None else "")
        for key, decision in decisions.items()
    )

    results: list[dict] = []
    if len(keys) == 2:
        if all_normal:
            t_statistic, p_value = welch_t_test(vals[0], vals[1])
            results.append(
                _result("welch_t", t_statistic, p_value, alpha, f"groups={keys}; {normality_note}")
            )

        u_statistic, p_value = mann_whitney_u(vals[0], vals[1])
        results.append(
            _result(
                "mann_whitney_u",
                u_statistic,
                p_value,
                alpha,
                f"groups={keys}; non_parametric_selected={not all_normal}; {normality_note}",
            )
        )
    else:
        if all_normal:
            f_statistic, p_value = one_way_anova(*vals)
            results.append(
                _result("one_way_anova", f_statistic, p_value, alpha, f"groups={keys}; {normality_note}")
            )

        h_statistic, p_value = kruskal_wallis(*vals)
        results.append(
            _result(
                "kruskal_wallis",
                h_statistic,
                p_value,
                alpha,
                f"groups={keys}; non_parametric_selected={not all_normal}; {normality_note}",
            )
        )

    return results
