"""Error rates, number-word accuracy and the tally of one condition of the speech benchmark.

Text is compared after ``app.domain.normalize.normalize``, the same clean-up ``tests.helpers.wer``
uses. Corpus rates are sums over utterances (all edits over all reference units), never a mean of
per-utterance rates, so a long sentence weighs more than a short one.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.normalize import normalize
from scripts.evalkit.stats import format_rate
from tests.support.hindi_numbers import WORDS_0_99

BOOTSTRAP_RESAMPLES = 1000
INTERVAL_TAILS = 0.025
# The numbers of WORDS_0_99 plus "hundred" and the two fraction words the golden cases use.
NUMBER_WORDS = frozenset(normalize(word) for word in (*WORDS_0_99, "सौ", "ढाई", "साढ़े"))

Edits = tuple[int, int]  # (edits, reference units)
Bp = tuple[int, int]


def edit_distance(a: Sequence[str], b: Sequence[str]) -> int:
    """Levenshtein distance: insertions, deletions and substitutions each cost one."""
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        current = [i]
        for j, y in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def word_edits(ref: str, hyp: str) -> Edits:
    """Word edits between the normalised texts and the number of reference words."""
    expected = normalize(ref).split()
    return edit_distance(expected, normalize(hyp).split()), len(expected)


def char_edits(ref: str, hyp: str) -> Edits:
    """Edits over the code points of the normalised texts (a space counts as one)."""
    expected = normalize(ref)
    return edit_distance(expected, normalize(hyp)), len(expected)


def corpus_rate(pairs: Sequence[Edits]) -> float:
    """All edits over all reference units; 0.0 when there are none."""
    total = sum(units for _, units in pairs)
    return sum(edits for edits, _ in pairs) / total if total else 0.0


def bootstrap_interval(
    pairs: Sequence[Edits], seed: int, resamples: int = BOOTSTRAP_RESAMPLES
) -> tuple[float, float]:
    """95% percentile interval of the corpus rate over utterances resampled with replacement.

    Seeded, so one seed always gives one interval. It is widened to hold the point estimate in the
    rare skewed case where the percentiles leave it out.
    """
    if not pairs:
        return 0.0, 0.0
    rng = random.Random(seed)
    count = len(pairs)
    rates = sorted(
        corpus_rate([pairs[rng.randrange(count)] for _ in range(count)]) for _ in range(resamples)
    )
    point = corpus_rate(pairs)
    low = rates[round(INTERVAL_TAILS * (resamples - 1))]
    high = rates[round((1 - INTERVAL_TAILS) * (resamples - 1))]
    return min(low, point), max(high, point)


def number_words_ok(ref: str, hyp: str) -> bool | None:
    """Whether every number word of ``ref`` is in ``hyp`` in the same order (extra words ignored).

    ``None`` when ``ref`` has no number word: that utterance is not counted. Words are compared
    exactly after normalisation, so a different spelling of a number counts as a miss.
    """
    wanted = [word for word in normalize(ref).split() if word in NUMBER_WORDS]
    if not wanted:
        return None
    heard = iter(normalize(hyp).split())
    return all(word in heard for word in wanted)  # `in` on an iterator consumes it: in order


@dataclass(frozen=True)
class Outcome:
    """One utterance in one condition: what was said, heard and extracted, against what is right."""

    ref: str
    heard: str
    expected_bp: Bp | None
    expected_red: frozenset[str]
    got_bp: Bp | None
    got_bp_uncertain: bool
    got_red: frozenset[str]


@dataclass(frozen=True)
class Summary:
    """The tally of one condition. Every count is K of N: the denominator sits beside it."""

    n: int
    wer: float
    wer_edits: int
    wer_words: int
    wer_low: float
    wer_high: float
    cer: float
    cer_edits: int
    cer_chars: int
    number_hits: int
    number_total: int
    bp_hits: int
    bp_total: int
    bp_uncertain_hits: int
    red_hits: int
    red_total: int
    false_alarms: int
    no_red_total: int
    empty_heard: int
    cer_low: float = 0.0  # seeded bootstrap interval of the CER, like the WER one
    cer_high: float = 0.0


def summarise(outcomes: Sequence[Outcome], seed: int) -> Summary:
    """Tally ``outcomes``; ``seed`` fixes the bootstrap of the WER interval."""
    words = [word_edits(o.ref, o.heard) for o in outcomes]
    chars = [char_edits(o.ref, o.heard) for o in outcomes]
    numbers = [r for r in (number_words_ok(o.ref, o.heard) for o in outcomes) if r is not None]
    with_bp = [o for o in outcomes if o.expected_bp is not None]
    bp_hits = [o for o in with_bp if o.got_bp == o.expected_bp]
    positives = [o for o in outcomes if o.expected_red]
    negatives = [o for o in outcomes if not o.expected_red]
    low, high = bootstrap_interval(words, seed)
    cer_low, cer_high = bootstrap_interval(chars, seed)
    return Summary(
        n=len(outcomes),
        wer=corpus_rate(words),
        wer_edits=sum(e for e, _ in words),
        wer_words=sum(u for _, u in words),
        wer_low=low,
        wer_high=high,
        cer=corpus_rate(chars),
        cer_edits=sum(e for e, _ in chars),
        cer_chars=sum(u for _, u in chars),
        number_hits=sum(numbers),
        number_total=len(numbers),
        bp_hits=len(bp_hits),
        bp_total=len(with_bp),
        bp_uncertain_hits=sum(o.got_bp_uncertain for o in bp_hits),
        red_hits=sum(o.expected_red <= o.got_red for o in positives),
        red_total=len(positives),
        false_alarms=sum(bool(o.got_red) for o in negatives),
        no_red_total=len(negatives),
        empty_heard=sum(not o.heard.strip() for o in outcomes),
        cer_low=cer_low,
        cer_high=cer_high,
    )


# --- the table -----------------------------------------------------------------------------------

COLUMNS = ("condition", "N", "WER", "CER", "number words", "BP exact", "BP unc", "red recall")
COLUMNS_LAST = "false alarms"


def _cells(name: str, s: Summary) -> list[str]:
    return [
        name,
        str(s.n),
        f"{s.wer:.3f} ({s.wer_edits}/{s.wer_words}; CI {s.wer_low:.3f}-{s.wer_high:.3f})",
        f"{s.cer:.3f} ({s.cer_edits}/{s.cer_chars})",
        format_rate(s.number_hits, s.number_total),
        format_rate(s.bp_hits, s.bp_total),
        f"{s.bp_uncertain_hits}/{s.bp_hits}",
        format_rate(s.red_hits, s.red_total),
        format_rate(s.false_alarms, s.no_red_total),
    ]


def format_table(rows: Sequence[tuple[str, Summary]]) -> str:
    """A plain fixed-width table, one line per condition (no colour, no dates, no timings)."""
    grid = [[*COLUMNS, COLUMNS_LAST], *(_cells(name, summary) for name, summary in rows)]
    widths = [max(len(line[i]) for line in grid) for i in range(len(grid[0]))]
    lines = [
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True))
        for line in grid
    ]
    return "\n".join(line.rstrip() for line in lines)
