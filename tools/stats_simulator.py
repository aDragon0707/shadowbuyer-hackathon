"""Mann-Whitney U sandbox for price disparity logic."""

from __future__ import annotations


def main() -> None:
    """Generate synthetic prices and run a non-parametric significance test."""

    try:
        import numpy as np
        from scipy.stats import mannwhitneyu
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency: numpy and scipy are required for stats_simulator.py."
        ) from exc

    rng = np.random.default_rng(seed=20260426)
    sg_prices = rng.normal(loc=100.0, scale=5.0, size=20)
    us_prices = rng.normal(loc=115.0, scale=5.0, size=20)

    result = mannwhitneyu(sg_prices, us_prices, alternative="two-sided")
    alpha = 0.05
    reject_h0 = result.pvalue < alpha

    print("Mann-Whitney U sandbox")
    print(f"n_sg: {len(sg_prices)}")
    print(f"n_us: {len(us_prices)}")
    print(f"mean_sg: {sg_prices.mean():.4f}")
    print(f"mean_us: {us_prices.mean():.4f}")
    print(f"mean_delta_pct: {((us_prices.mean() / sg_prices.mean()) - 1) * 100:.2f}%")
    print(f"u_statistic: {result.statistic:.4f}")
    print(f"p_value: {result.pvalue:.8f}")
    print(f"alpha: {alpha}")
    print(f"reject_h0: {reject_h0}")
    print("H0: two groups have no significant distributional difference")


if __name__ == "__main__":
    main()
