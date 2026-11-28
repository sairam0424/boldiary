"""Word error rate over normalised Hindi text."""

from __future__ import annotations

from app.domain.normalize import normalize


def wer(ref: str, hyp: str) -> float:
    """Word edit distance between ``ref`` and ``hyp``, divided by the words of ``ref``."""
    expected = normalize(ref).split()
    heard = normalize(hyp).split()
    if not expected:
        raise ValueError("the reference has no words")
    previous = list(range(len(heard) + 1))
    for i, word in enumerate(expected, start=1):
        current = [i]
        for j, other in enumerate(heard, start=1):
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (word != other))
            )
        previous = current
    return previous[-1] / len(expected)
