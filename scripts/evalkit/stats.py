"""Confidence intervals for K of N results (standard library only).

Every evaluation table in this repo reports a rate as K of N with a 95% Wilson score interval, never
as a bare percentage: with the case counts a hackathon can afford, the interval is wide and the
reader must see it.
"""

from __future__ import annotations

import math

Z_95 = 1.959963984540054  # the two-sided 95% point of the standard normal distribution


def wilson(hits: int, total: int, z: float = Z_95) -> tuple[float, float]:
    """The Wilson score interval (low, high) for ``hits`` successes in ``total`` trials."""
    if total <= 0 or hits < 0 or hits > total:
        raise ValueError(f"need 0 <= hits <= total and total > 0, got {hits} of {total}")
    rate = hits / total
    z2 = z * z
    denominator = 1 + z2 / total
    centre = (rate + z2 / (2 * total)) / denominator
    spread = z * math.sqrt(rate * (1 - rate) / total + z2 / (4 * total * total)) / denominator
    return max(0.0, centre - spread), min(1.0, centre + spread)


def zero_miss_lower_bound(total: int, confidence: float = 0.95) -> float:
    """Lower bound on the true rate when all ``total`` cases succeeded (one-sided, exact).

    The "rule of three" table: 29 cases give 0.90, 59 give 0.95 and 299 give 0.99 at 95% confidence.
    """
    if total <= 0 or not 0.0 < confidence < 1.0:
        raise ValueError(f"need total > 0 and 0 < confidence < 1, got {total} and {confidence}")
    return (1.0 - confidence) ** (1.0 / total)


def format_rate(hits: int, total: int) -> str:
    """``95/100 = 95.0% (95% CI 88.8-97.8)``, or ``0/0 = n/a`` when there are no cases."""
    if total == 0:
        return f"{hits}/{total} = n/a"
    low, high = wilson(hits, total)
    return f"{hits}/{total} = {100 * hits / total:.1f}% (95% CI {100 * low:.1f}-{100 * high:.1f})"
