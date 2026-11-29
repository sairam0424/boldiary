"""Scoring and the printout of the FLEURS sanity run.

Word and character errors come from ``scripts.evalkit.metrics`` (all edits over all reference units,
a seeded bootstrap interval over clips). A clip the server cut at its turn limit or refused is never
scored as zero and never dropped: it is counted and listed apart.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.normalize import fold, normalize
from scripts.evalkit.external import Manifest, Reference, digit_free
from scripts.evalkit.metrics import Edits, bootstrap_interval, char_edits, word_edits

SCORED, CUT, FAILED = "scored", "cut", "failed"
SHOWN_IDS = 10  # clip ids listed per class before "and N more"


@dataclass(frozen=True)
class ClipRun:
    clip_id: str
    seconds: float | None  # length of the audio, None when the file could not be read
    status: str  # SCORED, CUT (server turn limit) or FAILED (refused, or the stream broke)
    heard: str
    reason: str  # the server's turn_end reason, or why the clip failed


def read_outcome(result: Mapping[str, Any]) -> tuple[str, str, str]:
    """(status, transcript, reason) of one ``wsflow.run_clip`` result."""
    error = result.get("error")
    if error:
        return FAILED, "", str(error.get("code", "error"))
    turn_end = result.get("turn_end")
    if not turn_end:
        return FAILED, "", "no turn_end"
    reason = str(turn_end.get("reason", ""))
    return (CUT if reason == "max_turn" else SCORED), str(turn_end.get("text", "")), reason


@dataclass(frozen=True)
class Rate:
    edits: int
    units: int
    low: float
    high: float

    @property
    def value(self) -> float:
        return self.edits / self.units if self.units else 0.0

    def text(self) -> str:
        if not self.units:
            return "n/a"  # nothing was measured: 0.000 would read as a perfect score
        return (
            f"{self.value:.3f} ({self.edits}/{self.units}; 95% CI {self.low:.3f}-{self.high:.3f})"
        )


@dataclass(frozen=True)
class Row:
    label: str
    clips: int
    wer: Rate
    cer: Rate


def _rate(pairs: Sequence[Edits], seed: int) -> Rate:
    low, high = bootstrap_interval(pairs, seed)
    return Rate(sum(e for e, _ in pairs), sum(u for _, u in pairs), low, high)


def score_row(label: str, pairs: Sequence[tuple[str, str]], seed: int) -> Row:
    """Corpus WER and CER of (reference, hypothesis) pairs, each with its bootstrap interval."""
    words = [word_edits(ref, hyp) for ref, hyp in pairs]
    chars = [char_edits(ref, hyp) for ref, hyp in pairs]
    return Row(label, len(pairs), _rate(words, seed), _rate(chars, seed))


def folded(text: str) -> str:
    """``text`` after ``normalize``, each word reduced to its spelling-insensitive key."""
    return " ".join(fold(word) for word in normalize(text).split())


def build_rows(refs: Mapping[str, Reference], runs: Sequence[ClipRun], seed: int) -> list[Row]:
    """The table: the scored clips as they are, the no-digit subset, then the same hypotheses
    under other reference and spelling choices (and with the cut clips, when there are any)."""
    scored = [run for run in runs if run.status == SCORED]
    cut = [run for run in runs if run.status == CUT]
    norm = [(refs[run.clip_id].norm, run.heard) for run in scored]
    rows = [
        score_row("all scored clips", norm, seed),
        score_row(
            "clips with no digit in the reference", [p for p in norm if digit_free(p[0])], seed
        ),
    ]
    if cut:
        both = [(refs[run.clip_id].norm, run.heard) for run in (*scored, *cut)]
        rows.append(score_row("all clips, the cut ones included", both, seed))
    rows.append(
        score_row(
            "all scored, reference = raw_transcription",
            [(refs[run.clip_id].raw, run.heard) for run in scored],
            seed,
        )
    )
    rows.append(
        score_row(
            "all scored, spellings folded with app.domain.normalize.fold",
            [(folded(ref), folded(hyp)) for ref, hyp in norm],
            seed,
        )
    )
    return rows


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile (``q`` between 0 and 1) of a non-empty sequence."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


# --- the printout --------------------------------------------------------------------------------

REFERENCE_NOTE = (
    "reference: the FLEURS transcription column; reference and hypothesis both go through "
    "app.domain.normalize. Digits count as written, so a reference such as 120 can never match "
    "spoken number words: read the no-digit row for text without numbers. The last rows score "
    "the same hypotheses against the raw_transcription column and with spellings folded."
)


def _table(rows: Sequence[Row]) -> list[str]:
    grid = [("set", "clips", "WER", "CER")]
    grid += [(r.label, str(r.clips), r.wer.text(), r.cer.text()) for r in rows]
    widths = [max(len(line[i]) for line in grid) for i in range(4)]
    return [
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        for line in grid
    ]


def _listing(label: str, runs: Sequence[ClipRun], *, with_reason: bool) -> str:
    if not runs:
        return f"{label}: none"
    names = [f"{r.clip_id} ({r.reason})" if with_reason else r.clip_id for r in runs]
    more = f" and {len(names) - SHOWN_IDS} more" if len(names) > SHOWN_IDS else ""
    return f"{label}: {', '.join(names[:SHOWN_IDS])}{more}"


def format_report(
    manifest: Manifest,
    url: str,
    turn_limit_s: float | None,
    runs: Sequence[ClipRun],
    rows: Sequence[Row],
) -> str:
    """The whole printout. It holds no reference text, no date and no timing."""
    by_status = {s: [r for r in runs if r.status == s] for s in (SCORED, CUT, FAILED)}
    heard_runs = by_status[SCORED] + by_status[CUT]
    limit = "unknown" if turn_limit_s is None else f"{turn_limit_s:g} s"
    lengths = [r.seconds for r in runs if r.seconds is not None]
    length = (
        f"median {percentile(lengths, 0.5):.1f} s, 90th percentile {percentile(lengths, 0.9):.1f} s"
        if lengths
        else "n/a"
    )
    empty = sum(not r.heard.strip() for r in by_status[SCORED])
    ends = ", ".join(f"{k} {n}" for k, n in sorted(Counter(r.reason for r in heard_runs).items()))
    head = [
        f"BolDiary external sanity check: FLEURS Hindi {manifest.split} set "
        f"({manifest.dataset}, config {manifest.config})",
        "licence strings as published: dataset card CC-BY-4.0; its sentences come from FLoRes "
        "(CC BY-SA 4.0)",
        "what it is: read speech by native speakers of sentences from FLoRes (taken from "
        "Wikipedia), not ASHA speech, not noisy field audio; it says little about numbers, "
        "blood pressure or noise",
        f"pinned revision: {manifest.revision}",
        f"stack {url}; turn mode report; server turn limit {limit}",
        "These results are not comparable with the vendor's IITM or MUCS numbers (other test "
        "sets, vendor-reported, undated).",
        REFERENCE_NOTE,
        f"clips: {len(runs)} selected; {len(by_status[SCORED])} scored; {len(by_status[CUT])} cut "
        f"at the turn limit; {len(by_status[FAILED])} refused or failed",
        "Cut and refused clips are listed below: never scored as zero, never dropped silently.",
    ]
    tail = [
        f"clip length over the {len(lengths)} readable clips: {length}",
        f"clips with an empty hypothesis: {empty} of {len(by_status[SCORED])} scored clips "
        "(counted in the rates as every reference word missed)",
        f"turn ends: {ends or 'none'}",
        _listing("cut at the turn limit", by_status[CUT], with_reason=False),
        _listing("refused or failed", by_status[FAILED], with_reason=True),
    ]
    return "\n".join([*head, "", *_table(rows), "", *tail])
