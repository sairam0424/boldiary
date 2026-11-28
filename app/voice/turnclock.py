"""Turn endpointing on the audio clock (canonical contract C1).

A turn ends when the speaker has been silent for a mode-specific time, when nothing was said for
too long, or when the turn runs too long. Time is the number of audio milliseconds received, never
the wall clock, so the same recording always ends at the same moment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

EndReason = Literal["max_turn", "silence", "no_speech"]
MS_PER_S = 1000


@dataclass(frozen=True, slots=True)
class Limits:
    end_ms: int
    max_turn_ms: int
    no_speech_ms: int


LIMITS: dict[str, Limits] = {
    "report": Limits(end_ms=1800, max_turn_ms=60_000, no_speech_ms=8000),
    "confirm": Limits(end_ms=900, max_turn_ms=8000, no_speech_ms=6000),
    "correct": Limits(end_ms=1300, max_turn_ms=15_000, no_speech_ms=6000),
}


class TurnClock:
    """Decides, from the text heard so far, whether the current turn is over."""

    def __init__(self, mode: str, *, max_turn_s: float | None = None) -> None:
        try:
            limits = LIMITS[mode]
        except KeyError:
            raise ValueError(f"unknown turn mode {mode!r}") from None
        self._end_ms = limits.end_ms
        self._no_speech_ms = limits.no_speech_ms
        self._max_turn_ms = (
            limits.max_turn_ms if max_turn_s is None else int(max_turn_s * MS_PER_S)
        )
        self._last_text = ""
        self._activity_ms = 0
        self._has_text = False

    @property
    def has_text(self) -> bool:
        return self._has_text

    def on_text(self, audio_ms: int, text: str, *, is_final: bool) -> None:
        """Record what the recognizer heard. Activity is new text, or any non-empty final."""
        if not text:
            return
        self._has_text = True
        if is_final or text != self._last_text:
            self._activity_ms = audio_ms
        self._last_text = text

    def check(self, audio_ms: int) -> EndReason | None:
        if audio_ms >= self._max_turn_ms:
            return "max_turn"
        if self._has_text and audio_ms - self._activity_ms >= self._end_ms:
            return "silence"
        if not self._has_text and audio_ms >= self._no_speech_ms:
            return "no_speech"
        return None
