"""The speech benchmark's machine-readable export: one metric per cell of the printed table.

Ids are `speech.<condition>.<name>` (a hyphen in the condition becomes an underscore), for example
`speech.clean.bp_exact`, `speech.clean.red_recall`, `speech.clean.wer`, `speech.noise10.bp_exact`.
WER and CER are value metrics (corpus rate, seeded bootstrap interval, reference words or
characters as n, lower is better); every other row is a K of N. A row with no cases is left out.

The `silence` condition is the harness floor: it must fail. It is gated the other way round, so
the gate calls it a regression when silence starts to score (the harness has lost its ability to
fail), and its one K of N is the share of empty transcripts, which must not fall.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from scripts.evalkit import results, runinfo
from scripts.evalkit.metrics import Summary

FLOOR = "silence"
# On the floor a score going up is the regression: the harness has lost its ability to fail.
FLOOR_DIRECTIONS = {
    "wer": "higher",
    "cer": "higher",
    "number_words": "lower",
    "bp_exact": "lower",
    "red_recall": "lower",
    "empty_transcript": "higher",
}
_Rate = tuple[str, str, int, int, str]  # name, label, K, N, direction


def _rate_rows(s: Summary) -> list[_Rate]:
    return [
        ("number_words", "number words kept", s.number_hits, s.number_total, "higher"),
        ("bp_exact", "blood pressure exact", s.bp_hits, s.bp_total, "higher"),
        ("bp_uncertain", "matched BP flagged uncertain", s.bp_uncertain_hits, s.bp_hits, "lower"),
        ("red_recall", "red signs recalled", s.red_hits, s.red_total, "higher"),
        ("false_alarm", "red raised, no red sign", s.false_alarms, s.no_red_total, "lower"),
        ("empty_transcript", "empty transcripts", s.empty_heard, s.n, "lower"),
    ]


def _direction(condition: str, name: str, usual: str) -> str:
    return FLOOR_DIRECTIONS.get(name, usual) if condition == FLOOR else usual


def _error_metrics(prefix: str, condition: str, s: Summary) -> list[dict[str, Any]]:
    rows = (
        ("wer", "word error rate", s.wer, (s.wer_low, s.wer_high), s.wer_words),
        ("cer", "character error rate", s.cer, (s.cer_low, s.cer_high), s.cer_chars),
    )
    return [
        results.value_metric(
            prefix + name,
            label,
            value,
            min(low, value),
            max(high, value),
            n,
            _direction(condition, name, "lower"),
        )
        for name, label, value, (low, high), n in rows
        if n > 0
    ]


def _condition_metrics(condition: str, s: Summary) -> list[dict[str, Any]]:
    prefix = f"speech.{condition.replace('-', '_')}."
    rates = [
        results.rate_metric(prefix + name, label, hits, total, _direction(condition, name, usual))
        for name, label, hits, total, usual in _rate_rows(s)
        if total > 0
    ]
    return [*_error_metrics(prefix, condition, s), *rates]


def speech_document(
    rows: Sequence[tuple[str, Summary]],
    *,
    corpus_size: int,
    seed: int,
    stream_errors: int,
    git_sha: str,
    created: str,
) -> dict[str, Any]:
    """The run document of one benchmark run: its table rows in table order."""
    metrics = [m for condition, summary in rows for m in _condition_metrics(condition, summary)]
    return results.run_document(
        suite="speech",
        set_name="speech-corpus",
        git_sha=git_sha,
        created=created,
        metrics=metrics,
        failures=[],
        seed=seed,
        corpus_size=corpus_size,
        stream_errors=stream_errors,
    )


def run_document(
    rows: Sequence[tuple[str, Summary]],
    *,
    corpus_size: int,
    seed: int,
    stream_errors: int,
    created: str = "",
) -> dict[str, Any]:
    """`speech_document` stamped with the commit of this checkout."""
    return speech_document(
        rows,
        corpus_size=corpus_size,
        seed=seed,
        stream_errors=stream_errors,
        git_sha=runinfo.git_sha(),
        created=created,
    )
