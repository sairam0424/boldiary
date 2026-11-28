"""The printout of the speech benchmark: header, table, controls block and the real-voice line.

Plain text, no colour, no dates, no timings: the same results always print the same text.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.config import PIPER_VOICE
from scripts.evalkit.audio import SILENCE_SECONDS
from scripts.evalkit.metrics import Summary, format_table
from scripts.evalkit.stats import format_rate

CAVEAT = (
    f"Every audio condition is the app's own synthetic voice (Piper, default model {PIPER_VOICE}) "
    "reading the script, not a real speaker. The babble rows mix in that same voice saying a "
    "different sentence: one voice over itself, not several people talking at once. Compare the "
    "rows with each other; they do not measure how real speech is recognised."
)
LEGEND = (
    "K/N = share with its 95 per cent Wilson interval. WER and CER are errors/reference units over "
    "the whole corpus, not a mean of utterances; the WER interval is a seeded bootstrap over "
    "utterances. BP unc = matched blood pressures the extractor flagged uncertain."
)


def _controls(rows: Mapping[str, Summary], stream_errors: int) -> list[str]:
    lines = ["controls"]
    if (text_only := rows.get("text-only")) is not None:
        lines.append(
            "  text-only (ceiling): the extractor read the script text, no audio. "
            f"BP exact {format_rate(text_only.bp_hits, text_only.bp_total)}; "
            f"red recall {format_rate(text_only.red_hits, text_only.red_total)}; "
            f"false alarms {format_rate(text_only.false_alarms, text_only.no_red_total)}. "
            "A speech row below this one lost the difference to the speech stage."
        )
    if (floor := rows.get("silence")) is not None:
        lines.append(
            f"  silence (floor): {SILENCE_SECONDS:g} s of zeros per utterance. Empty transcripts "
            f"{floor.empty_heard}/{floor.n}; WER {floor.wer:.3f}; BP exact "
            f"{floor.bp_hits}/{floor.bp_total}; red recall {floor.red_hits}/{floor.red_total}. "
            "WER 1.000 and BP 0 show that the harness can fail."
        )
    lines.append(f"  speech-stream errors (counted as empty transcripts): {stream_errors}")
    return lines


def real_voice_line(recorded: int, total: int, skipped: Sequence[tuple[str, str]]) -> str:
    """The last line: how many of the manifest's clips were recorded (and why some were skipped)."""
    notes = "".join(f"; {name} skipped ({problem})" for name, problem in skipped)
    if recorded == 0:
        return f"real-voice: not recorded yet (0 of {total}){notes}"
    return f"real-voice: {recorded} of {total} clips recorded and measured{notes}"


def render_report(
    *,
    url: str,
    seed: int,
    corpus_size: int,
    rows: Sequence[tuple[str, Summary]],
    real_line: str,
    stream_errors: int,
) -> str:
    """The whole printout, ending with ``real_line``."""
    header = [
        "BolDiary speech-in, record-out benchmark",
        f"stack {url}; seed {seed}; {corpus_size} scripted utterances (fictional text only)",
        CAVEAT,
        LEGEND,
    ]
    return "\n".join(
        [*header, "", format_table(rows), "", *_controls(dict(rows), stream_errors), "", real_line]
    )
