"""Confidence intervals for K of N results, the way every evaluation table in this repo reports them."""

import math

import pytest
from scripts.evalkit.stats import format_rate, wilson, zero_miss_lower_bound


def test_wilson_95_of_100_matches_the_published_interval():
    low, high = wilson(95, 100)
    assert low == pytest.approx(0.8883, abs=5e-4)
    assert high == pytest.approx(0.9784, abs=5e-4)


def test_wilson_with_no_hits_has_a_zero_floor_and_a_real_ceiling():
    low, high = wilson(0, 29)
    assert low == 0.0
    assert high == pytest.approx(3.8416 / (29 + 3.8416), abs=1e-4)


def test_wilson_with_every_hit_has_a_ceiling_of_one_and_a_floor_below_it():
    low, high = wilson(59, 59)
    assert high == 1.0
    assert low == pytest.approx(59 / (59 + 3.8416), abs=1e-4)


@pytest.mark.parametrize("k, n", [(0, 1), (1, 1), (3, 10), (50, 100), (7, 8), (1, 400)])
def test_wilson_interval_always_contains_the_observed_rate_and_stays_in_0_1(k, n):
    low, high = wilson(k, n)
    assert 0.0 <= low <= k / n <= high <= 1.0


def test_wilson_gets_narrower_with_more_cases_at_the_same_rate():
    narrow = wilson(80, 100)
    wide = wilson(8, 10)
    assert (narrow[1] - narrow[0]) < (wide[1] - wide[0])


@pytest.mark.parametrize("k, n", [(1, 0), (0, 0), (-1, 5), (6, 5)])
def test_wilson_rejects_impossible_counts(k, n):
    with pytest.raises(ValueError):
        wilson(k, n)


@pytest.mark.parametrize(
    "n, bound",
    [(29, 0.90), (59, 0.95), (299, 0.99)],
)
def test_zero_miss_lower_bound_reproduces_the_rule_of_three_table(n, bound):
    assert zero_miss_lower_bound(n) >= bound
    assert zero_miss_lower_bound(n - 1) < bound


def test_zero_miss_lower_bound_is_the_exact_one_sided_value():
    assert zero_miss_lower_bound(59) == pytest.approx(0.05 ** (1 / 59))
    assert zero_miss_lower_bound(59, confidence=0.99) == pytest.approx(0.01 ** (1 / 59))


@pytest.mark.parametrize("n, confidence", [(0, 0.95), (-3, 0.95), (10, 0.0), (10, 1.0)])
def test_zero_miss_lower_bound_rejects_bad_arguments(n, confidence):
    with pytest.raises(ValueError):
        zero_miss_lower_bound(n, confidence=confidence)


def test_format_rate_shows_k_of_n_a_percentage_and_the_interval():
    assert format_rate(95, 100) == "95/100 = 95.0% (95% CI 88.8-97.8)"


def test_format_rate_with_no_cases_says_so_instead_of_dividing_by_zero():
    assert format_rate(0, 0) == "0/0 = n/a"


def test_format_rate_never_prints_nan():
    for k, n in [(0, 5), (5, 5), (2, 3)]:
        assert not math.isnan(wilson(k, n)[0])
        assert "nan" not in format_rate(k, n).lower()
