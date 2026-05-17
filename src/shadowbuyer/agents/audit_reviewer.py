"""AuditReviewer - aggregation, Mann-Whitney testing, disparity labelling."""

from __future__ import annotations

import logging
import math
import uuid
from collections import Counter, defaultdict
from itertools import combinations
from statistics import median
from datetime import datetime, timezone

from shadowbuyer.agents.base import BaseAgent
from shadowbuyer.models.extraction import ExtractionResult, OfferObservation
from shadowbuyer.models.report import (
    ConditionEquivalenceCheck,
    ConditionEquivalenceSummary,
    CountryAggregate,
    DisparityLabel,
    DisparityReport,
    PairwiseDifference,
    StatisticalSummary,
    StatTestResult,
)
from shadowbuyer.stats.fx import FX_RATE_SOURCE, current_fx_rate_records, normalize_price_to_usd
from shadowbuyer.stats.tests import mann_whitney_u_test

logger = logging.getLogger(__name__)

ObservationLike = ExtractionResult | OfferObservation


class AuditReviewer(BaseAgent):
    """Aggregate extraction results and run primary non-parametric tests."""

    def __init__(
        self,
        reviewer_id: str,
        significance_alpha: float = 0.05,
        min_samples_per_country: int = 5,
    ) -> None:
        super().__init__(reviewer_id)
        if min_samples_per_country < 1:
            raise ValueError("min_samples_per_country must be at least 1")
        self._alpha = significance_alpha
        self._min_samples_per_country = min_samples_per_country

    async def run(  # type: ignore[override]
        self,
        observations: list[ObservationLike],
        experiment_id: str,
        countries: list[str] | None = None,
    ) -> DisparityReport:
        by_country: dict[str, list[float]] = defaultdict(list)
        gross_by_country: dict[str, list[float]] = defaultdict(list)
        base_by_country: dict[str, list[float]] = defaultdict(list)
        n_failed_by_country: dict[str, int] = defaultdict(int)
        promotions_by_country: dict[str, set[str]] = defaultdict(set)
        cancellation_by_country: dict[str, set[str]] = defaultdict(set)
        target_offer_status_counts: Counter[str] = Counter()

        country_order = _country_order(observations, countries)
        for obs in observations:
            if isinstance(obs, ExtractionResult) and obs.target_room_title:
                target_offer_status_counts[obs.offer_block_match_status] += 1
            country = _observation_country(obs)
            price = _observation_price(obs)
            if price is None:
                n_failed_by_country[country] += 1
            else:
                by_country[country].append(price)

            gross_price = _observation_gross_price(obs)
            if gross_price is not None:
                gross_by_country[country].append(gross_price)

            base_price = _observation_base_price(obs)
            if base_price is not None:
                base_by_country[country].append(base_price)

            promotion = _observation_promotion(obs)
            if promotion:
                promotions_by_country[country].add(promotion)

            cancellation = _observation_cancellation(obs)
            if cancellation:
                cancellation_by_country[country].add(cancellation)

        aggregates = [
            _aggregate_country(
                country,
                by_country.get(country, []),
                gross_by_country.get(country, []),
                base_by_country.get(country, []),
                n_failed_by_country.get(country, 0),
            )
            for country in country_order
        ]

        stat_tests, pairwise_differences = self._pairwise_mann_whitney(
            by_country,
            country_order,
        )
        supplementary_tests = [
            *self._supplementary_lens_tests(
                gross_by_country,
                country_order,
                value_basis="gross_price_usd_estimate",
            ),
            *self._supplementary_lens_tests(
                base_by_country,
                country_order,
                value_basis="base_price_usd_estimate",
            ),
        ]
        condition_equivalence = _condition_equivalence_summary(
            observations,
            country_order,
        )
        primary_p_value = _primary_p_value(stat_tests)
        confidence = 1.0 - primary_p_value if primary_p_value is not None else None
        is_significant = any(test.significant for test in stat_tests)
        labels = self._assign_labels(
            is_significant=is_significant,
            stat_tests=stat_tests,
            promotions_by_country=promotions_by_country,
            cancellation_by_country=cancellation_by_country,
            country_order=country_order,
            n_testable_countries=sum(
                1
                for country in country_order
                if len(by_country.get(country, [])) >= self._min_samples_per_country
            ),
            condition_equivalence=condition_equivalence,
        )
        notes = self._build_notes(
            aggregates,
            stat_tests,
            pairwise_differences,
            target_offer_status_counts=target_offer_status_counts,
        )
        notes.extend(_gross_adjustment_notes(observations, country_order))
        notes.extend(_base_price_notes(observations, country_order))
        fx_rate_records = current_fx_rate_records()

        summary = StatisticalSummary(
            experiment_id=experiment_id,
            generated_at=datetime.now(timezone.utc),
            countries=country_order,
            aggregates=aggregates,
            tests=stat_tests,
            supplementary_tests=supplementary_tests,
            alpha=self._alpha,
            primary_inference="mann_whitney_u",
            nonparametric_preferred=True,
            repeated_sampling_used=len(observations) > len(country_order),
            fingerprint_controlled=True,
            n_total_samples=len(observations),
            n_failed_samples=sum(n_failed_by_country.values()),
            methodology_notes=notes,
            condition_equivalence=condition_equivalence,
            fx_rate_records=fx_rate_records,
        )

        report = DisparityReport(
            report_id=str(uuid.uuid4()),
            experiment_id=experiment_id,
            generated_at=datetime.now(timezone.utc),
            countries=country_order,
            aggregates=aggregates,
            stat_tests=stat_tests,
            supplementary_stat_tests=supplementary_tests,
            statistical_summary=summary,
            pairwise_differences=pairwise_differences,
            condition_equivalence=condition_equivalence,
            is_significant=is_significant,
            primary_p_value=primary_p_value,
            confidence=confidence,
            max_abs_mean_difference=_max_abs(
                diff.mean_difference for diff in pairwise_differences
            ),
            max_abs_median_difference=_max_abs(
                diff.median_difference for diff in pairwise_differences
            ),
            labels=labels,
            methodology_notes=notes,
            fx_rate_records=fx_rate_records,
            jitter_disclosed=True,
            fingerprint_controlled=True,
            repeated_sampling_used=len(observations) > len(country_order),
            n_countries=len(country_order),
            n_total_samples=len(observations),
        )
        if condition_equivalence.evaluated:
            report.methodology_notes.append(condition_equivalence.methodology_note)
            if not condition_equivalence.equivalent:
                report.methodology_notes.append(
                    "Condition-equivalence gate is not passed; price deltas must "
                    "be interpreted with the listed condition/tax/basis caveats."
                )
        logger.info(
            "AuditReviewer produced report %s with %d Mann-Whitney test(s)",
            report.report_id,
            len(stat_tests),
        )
        return report

    def _pairwise_mann_whitney(
        self,
        by_country: dict[str, list[float]],
        countries: list[str],
        *,
        value_basis: str = "normalized_usd_price",
        test_name: str = "mann_whitney_u",
    ) -> tuple[list[StatTestResult], list[PairwiseDifference]]:
        stat_tests: list[StatTestResult] = []
        pairwise_differences: list[PairwiseDifference] = []
        testable = [
            country
            for country in countries
            if len(by_country.get(country, [])) >= self._min_samples_per_country
        ]

        for country_a, country_b in combinations(testable, 2):
            values_a = by_country[country_a]
            values_b = by_country[country_b]
            raw = mann_whitney_u_test(
                values_a,
                values_b,
                alpha=self._alpha,
                group_a=country_a,
                group_b=country_b,
            )
            raw["test_name"] = test_name
            raw["note"] = str(raw["note"]).replace(
                "normalized_usd_price",
                value_basis,
            )
            test = StatTestResult(**raw)
            stat_tests.append(test)
            pairwise_differences.append(
                _pairwise_difference(country_a, country_b, values_a, values_b, test)
            )

        return stat_tests, pairwise_differences

    def _supplementary_lens_tests(
        self,
        by_country: dict[str, list[float]],
        countries: list[str],
        *,
        value_basis: str,
    ) -> list[StatTestResult]:
        tests, _ = self._pairwise_mann_whitney(
            by_country,
            countries,
            value_basis=value_basis,
            test_name=f"mann_whitney_u_{value_basis}",
        )
        return tests

    def _assign_labels(
        self,
        *,
        is_significant: bool,
        stat_tests: list[StatTestResult],
        promotions_by_country: dict[str, set[str]],
        cancellation_by_country: dict[str, set[str]],
        country_order: list[str],
        n_testable_countries: int,
        condition_equivalence: ConditionEquivalenceSummary | None = None,
    ) -> list[DisparityLabel]:
        labels: list[DisparityLabel] = []

        if n_testable_countries < 2 or not stat_tests:
            labels.append(DisparityLabel.INSUFFICIENT_DATA)
        elif is_significant:
            labels.append(DisparityLabel.PRICE_DISPARITY)

        if _has_cross_country_variation(promotions_by_country, country_order):
            labels.append(DisparityLabel.PROMOTION_DISPARITY)

        if _has_cross_country_variation(cancellation_by_country, country_order):
            labels.append(DisparityLabel.CONDITIONS_DISPARITY)

        if _has_fee_transparency_asymmetry(condition_equivalence):
            labels.append(DisparityLabel.FEE_TRANSPARENCY_ASYMMETRY)
            if DisparityLabel.CONDITIONS_DISPARITY not in labels:
                labels.append(DisparityLabel.CONDITIONS_DISPARITY)

        if not labels:
            labels.append(DisparityLabel.NO_DISPARITY)
        return labels

    def _build_notes(
        self,
        aggregates: list[CountryAggregate],
        stat_tests: list[StatTestResult],
        pairwise_differences: list[PairwiseDifference],
        *,
        target_offer_status_counts: Counter[str] | None = None,
    ) -> list[str]:
        notes: list[str] = [
            "Primary inference path: pairwise two-sided Mann-Whitney U on normalized_usd_price values.",
            "Significance threshold alpha=0.05; labels describe consumer-facing disparity, not legal discrimination.",
            "Fingerprint is assumed Coordinator-controlled; jitter is dispatch-level metadata only.",
            f"Minimum clean price samples per country for Mann-Whitney U: {self._min_samples_per_country}.",
            f"FX preprocessing source: {FX_RATE_SOURCE}.",
        ]
        if not stat_tests:
            notes.append(
                "Insufficient clean price data above the minimum sample gate for "
                "cross-country statistical testing."
            )
        if target_offer_status_counts:
            notes.append(
                "Target offer-block gate status counts: "
                f"{dict(sorted(target_offer_status_counts.items()))}. Null prices "
                "from unmatched target blocks are preserved as failed extraction samples."
            )
        for agg in aggregates:
            if agg.n_success < self._min_samples_per_country:
                notes.append(
                    f"Country {agg.country}: n_success={agg.n_success} below "
                    f"min_samples_per_country={self._min_samples_per_country}; "
                    "excluded from Mann-Whitney testing."
                )
            if agg.n_failed > 0:
                notes.append(
                    f"Country {agg.country}: {agg.n_failed} failed/null-price sample(s) "
                    "recorded and excluded from price distribution tests."
                )
        for diff in pairwise_differences:
            notes.append(
                f"{diff.country_a} vs {diff.country_b}: mean_delta={diff.mean_difference}, "
                f"median_delta={diff.median_difference}, p={diff.p_value}, "
                f"confidence={diff.confidence}, significant={diff.is_significant}."
            )
        return notes


def _country_order(
    observations: list[ObservationLike],
    countries: list[str] | None,
) -> list[str]:
    if countries:
        return [_normalize_country(country) for country in countries]
    return sorted({_observation_country(obs) for obs in observations})


def _observation_country(obs: ObservationLike) -> str:
    if isinstance(obs, ExtractionResult):
        return obs.audit_group_key or obs.proxy_country
    return _normalize_country(obs.country)


def _observation_price(obs: ObservationLike) -> float | None:
    if isinstance(obs, ExtractionResult):
        if obs.normalized_usd_price is not None:
            return obs.normalized_usd_price
        raw_price = obs.raw_price if obs.raw_price is not None else obs.price_value
        raw_currency = obs.raw_currency or obs.currency
        return normalize_price_to_usd(raw_currency, raw_price)

    if obs.price.normalized_usd_price is not None:
        return obs.price.normalized_usd_price
    raw_price = obs.price.raw_price
    if raw_price is None:
        raw_price = obs.price.amount
    raw_currency = obs.price.raw_currency or obs.price.currency
    return normalize_price_to_usd(raw_currency, raw_price)


def _observation_gross_price(obs: ObservationLike) -> float | None:
    if isinstance(obs, ExtractionResult):
        return obs.gross_price_usd_estimate
    return obs.price.gross_price_usd_estimate


def _observation_base_price(obs: ObservationLike) -> float | None:
    if isinstance(obs, ExtractionResult):
        return obs.base_price_usd_estimate
    return obs.price.base_price_usd_estimate


def _observation_promotion(obs: ObservationLike) -> str | None:
    if isinstance(obs, ExtractionResult):
        return obs.promotion_label or _first_text(obs.promotion_texts)
    return obs.conditions.promotion_label or _first_text(obs.conditions.promotion_texts)


def _observation_cancellation(obs: ObservationLike) -> str | None:
    if isinstance(obs, ExtractionResult):
        return obs.cancellation_policy or _first_text(obs.condition_texts)
    return obs.conditions.cancellation_policy or _first_text(obs.conditions.condition_texts)


def _first_text(values: list[str]) -> str | None:
    for value in values:
        cleaned = value.strip()
        if cleaned:
            return cleaned
    return None


def _normalize_country(country: str) -> str:
    cleaned = country.strip()
    return cleaned.upper() if len(cleaned) == 2 else cleaned


def _aggregate_country(
    country: str,
    values: list[float],
    gross_values: list[float],
    base_values: list[float],
    n_failed: int,
) -> CountryAggregate:
    return CountryAggregate(
        country=country,
        n_success=len(values),
        n_failed=n_failed,
        price_amounts=list(values),
        mean_price=_mean(values),
        median_price=median(values) if values else None,
        std_price=_std(values),
        gross_price_amounts=list(gross_values),
        mean_gross_price=_mean(gross_values),
        median_gross_price=median(gross_values) if gross_values else None,
        base_price_amounts=list(base_values),
        mean_base_price=_mean(base_values),
        median_base_price=median(base_values) if base_values else None,
    )


def _pairwise_difference(
    country_a: str,
    country_b: str,
    values_a: list[float],
    values_b: list[float],
    test: StatTestResult,
) -> PairwiseDifference:
    mean_a = _mean(values_a)
    mean_b = _mean(values_b)
    median_a = median(values_a) if values_a else None
    median_b = median(values_b) if values_b else None
    mean_delta = mean_b - mean_a if mean_a is not None and mean_b is not None else None
    median_delta = (
        median_b - median_a if median_a is not None and median_b is not None else None
    )
    relative_delta = (
        (mean_delta / mean_a) * 100.0
        if mean_delta is not None and mean_a not in (None, 0)
        else None
    )
    confidence = 1.0 - test.p_value
    return PairwiseDifference(
        country_a=country_a,
        country_b=country_b,
        mean_difference=mean_delta,
        median_difference=median_delta,
        relative_mean_difference_pct=relative_delta,
        p_value=test.p_value,
        confidence=confidence,
        is_significant=test.significant,
    )


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _std(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    avg = sum(values) / len(values)
    return math.sqrt(sum((value - avg) ** 2 for value in values) / (len(values) - 1))


def _primary_p_value(stat_tests: list[StatTestResult]) -> float | None:
    values = [test.p_value for test in stat_tests if not math.isnan(test.p_value)]
    return min(values) if values else None


def _max_abs(values: object) -> float | None:
    filtered = [abs(value) for value in values if value is not None]
    return max(filtered) if filtered else None


def _has_cross_country_variation(
    values_by_country: dict[str, set[str]],
    country_order: list[str],
) -> bool:
    if len(country_order) < 2:
        return False
    normalized = {
        tuple(sorted(values_by_country.get(country, set())))
        for country in country_order
    }
    return len(normalized) > 1


def _has_fee_transparency_asymmetry(
    condition_equivalence: ConditionEquivalenceSummary | None,
) -> bool:
    if condition_equivalence is None or not condition_equivalence.evaluated:
        return False
    for check in condition_equivalence.checks:
        if check.field == "taxes_fees_included_excluded" and not check.equivalent:
            return True
    return False


def _condition_equivalence_summary(
    observations: list[ObservationLike],
    country_order: list[str],
) -> ConditionEquivalenceSummary:
    target_observations = [
        obs
        for obs in observations
        if isinstance(obs, ExtractionResult) and obs.target_room_title
    ]
    if not target_observations:
        return ConditionEquivalenceSummary(
            evaluated=False,
            equivalent=False,
            methodology_note=(
                "Condition-equivalence gate not evaluated because no target-room "
                "same-offer extraction was requested."
            ),
        )

    checks = [
        _condition_check(
            "cancellation_policy",
            target_observations,
            country_order,
            lambda obs: _normalize_text_value(obs.cancellation_policy),
        ),
        _condition_check(
            "breakfast_included",
            target_observations,
            country_order,
            lambda obs: obs.breakfast_included,
        ),
        _condition_check(
            "taxes_fees_included_excluded",
            target_observations,
            country_order,
            lambda obs: _tax_fee_signature(obs),
        ),
        _condition_check(
            "price_basis",
            target_observations,
            country_order,
            lambda obs: _basis_signature(obs.price_basis),
        ),
    ]
    blocking = [check.field for check in checks if not check.equivalent]
    equivalent = not blocking
    return ConditionEquivalenceSummary(
        evaluated=True,
        equivalent=equivalent,
        checks=checks,
        blocking_fields=blocking,
        methodology_note=(
            "Condition-equivalence gate evaluated cancellation, breakfast, "
            "tax/fee inclusion/exclusion, and total-vs-per-night basis from "
            "target-block extraction fields. Null values remain explicit and "
            "block equivalence when countries differ."
        ),
    )


def _gross_adjustment_notes(
    observations: list[ObservationLike],
    country_order: list[str],
) -> list[str]:
    rows: list[str] = []
    for country in country_order:
        values = [
            obs.gross_price_usd_estimate
            for obs in observations
            if isinstance(obs, ExtractionResult)
            and obs.proxy_country == country
            and obs.gross_price_usd_estimate is not None
        ]
        if not values:
            continue
        rows.append(
            f"{country}: gross_price_usd_estimate values available from visible "
            f"tax/fee adjustment layer: {values}."
        )
    if not rows:
        return []
    return [
        (
            "Tax/fee adjustment layer is informational and conservative: "
            "normalized_usd_price remains the primary statistical basis unless "
            "the experiment explicitly switches to gross_price_usd_estimate."
        ),
        *rows,
    ]


def _base_price_notes(
    observations: list[ObservationLike],
    country_order: list[str],
) -> list[str]:
    extraction_observations = [
        obs for obs in observations if isinstance(obs, ExtractionResult)
    ]
    if not extraction_observations:
        return []

    rows: list[str] = []
    unavailable_rows: list[str] = []
    for country in country_order:
        country_observations = [
            obs for obs in extraction_observations if obs.proxy_country == country
        ]
        values = [
            obs.base_price_usd_estimate
            for obs in country_observations
            if obs.base_price_usd_estimate is not None
        ]
        if values:
            rows.append(
                f"{country}: base_price_usd_estimate values available from "
                f"tax/fee stripping layer: {values}."
            )
        unavailable = [
            obs.base_price_adjustment_note
            for obs in country_observations
            if obs.base_price_usd_estimate is None
            and obs.base_price_adjustment_note
        ]
        if unavailable:
            counts = dict(sorted(Counter(unavailable).items()))
            unavailable_rows.append(
                f"{country}: base_price_usd_estimate unavailable/null notes: {counts}."
            )

    if not rows and not unavailable_rows:
        return []
    return [
        (
            "Tax-stripped base_price_usd_estimate is a conservative derived "
            "lens for professor-requested net/base-rate comparison. Values are "
            "only emitted when visible evidence supports the stripping; null is "
            "kept instead of reverse-engineering hidden taxes or fees."
        ),
        *rows,
        *unavailable_rows,
    ]


def _condition_check(
    field: str,
    observations: list[ExtractionResult],
    country_order: list[str],
    getter: object,
) -> ConditionEquivalenceCheck:
    values_by_country: dict[str, list[str | bool | None]] = {}
    for country in country_order:
        values: list[str | bool | None] = []
        for obs in observations:
            if obs.proxy_country != country:
                continue
            value = getter(obs)  # type: ignore[operator]
            if value not in values:
                values.append(value)
        values_by_country[country] = values or [None]

    signatures = {
        country: tuple(_value_signature(value) for value in values)
        for country, values in values_by_country.items()
    }
    equivalent = len(set(signatures.values())) == 1
    return ConditionEquivalenceCheck(
        field=field,
        equivalent=equivalent,
        values_by_country=values_by_country,
        note="equivalent across countries" if equivalent else "country values differ",
    )


def _tax_fee_signature(obs: ExtractionResult) -> str | None:
    if obs.taxes_included is True:
        return "included"
    if obs.taxes_included is False:
        return "excluded_or_not_included"
    text = " ".join(obs.taxes_fees_texts or obs.condition_texts).lower()
    if not text:
        return None
    excluded_markers = (
        "excluded",
        "not included",
        "excludes",
        "resort fee",
        "city tax",
    )
    included_markers = (
        "included",
        "includes taxes",
        "includes taxes and charges",
        "taxes included",
    )
    if any(marker in text for marker in excluded_markers):
        return "excluded_or_not_included"
    if any(marker in text for marker in included_markers):
        return "included"
    return None


def _basis_signature(value: str | None) -> str | None:
    if value is None:
        return None
    if value.startswith("total_stay"):
        return "total_stay"
    if value == "per_night":
        return "per_night"
    return value


def _normalize_text_value(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.casefold().split())
    return cleaned or None


def _value_signature(value: str | bool | None) -> str:
    if value is None:
        return "<null>"
    if isinstance(value, bool):
        return str(value).lower()
    return value
