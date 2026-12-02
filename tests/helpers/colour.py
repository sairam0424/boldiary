"""WCAG contrast of two CSS colours as `getComputedStyle` writes them ("rgb(11, 87, 208)", "rgba(0, 0, 0, 0.5)")."""

from __future__ import annotations

import re


def _channels(colour: str) -> list[float]:
    return [float(c) for c in re.findall(r"[\d.]+", colour)[:3]]


def luminance(colour: str) -> float:
    linear = [
        c / 255 / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4
        for c in _channels(colour)
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)
