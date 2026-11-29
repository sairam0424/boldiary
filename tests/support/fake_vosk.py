"""A stand-in for a Vosk recogniser that answers with scripted hypotheses.

It speaks the two JSON shapes of the real recogniser (checked against the Vosk 0.3.45 source):
without ``SetMaxAlternatives`` a result is ``{"text", "result": [{"word", "conf", ...}]}``, and with
it a result is ``{"alternatives": [{"text", "confidence", "result": [{"word", "start", "end"}]}]}``:
no top-level ``text`` and no word confidence. Nothing here needs the Vosk model or its wheel.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from collections.abc import Mapping, Sequence

WORD_SECONDS = 0.3
WORD_CONFIDENCE = 0.9
EMPTY_ALTERNATIVES = '{"alternatives" : [{"text": "", "confidence" : 1.0}] }'


def word_items(text: str, *, conf: float | None) -> list[dict[str, object]]:
    """The per-word entries of a result for ``text``; N-best entries carry no confidence."""
    items: list[dict[str, object]] = []
    for index, word in enumerate(text.split()):
        item: dict[str, object] = {
            "word": word,
            "start": round(index * WORD_SECONDS, 2),
            "end": round((index + 1) * WORD_SECONDS, 2),
        }
        if conf is not None:
            item["conf"] = conf
        items.append(item)
    return items


def plain_result(text: str) -> str:
    """A result as Vosk gives it with no alternatives asked for."""
    if not text:
        return json.dumps({"text": ""})
    return json.dumps(
        {"result": word_items(text, conf=WORD_CONFIDENCE), "text": text}, ensure_ascii=False
    )


def alternatives_result(hypotheses: Sequence[str], limit: int) -> str:
    """A result as Vosk gives it after ``SetMaxAlternatives(limit)``: the best ``limit`` paths."""
    chosen = list(hypotheses)[:limit]
    if not chosen:
        return EMPTY_ALTERNATIVES
    entries = [
        {"confidence": 300.0 - rank, "result": word_items(text, conf=None), "text": text}
        for rank, text in enumerate(chosen)
    ]
    return json.dumps({"alternatives": entries}, ensure_ascii=False)


class FakeRecognizer:
    """``segments`` maps the number of a ``AcceptWaveform`` call to the hypotheses of the final
    result it returns (best first); ``closing`` is what ``FinalResult`` returns."""

    def __init__(
        self,
        segments: Mapping[int, Sequence[str]] | None = None,
        closing: Sequence[str] = (),
        *,
        max_alternatives: int = 0,
    ) -> None:
        self.segments = {call: list(texts) for call, texts in (segments or {}).items()}
        self.closing = list(closing)
        self.max_alternatives = max_alternatives
        self.words = False
        self.calls = 0
        self._last: list[str] = []

    def SetWords(self, enabled: bool) -> None:
        self.words = enabled

    def SetMaxAlternatives(self, limit: int) -> None:
        self.max_alternatives = limit

    def _render(self, hypotheses: Sequence[str]) -> str:
        if self.max_alternatives > 0:
            return alternatives_result(hypotheses, self.max_alternatives)
        return plain_result(hypotheses[0] if hypotheses else "")

    def AcceptWaveform(self, frame: bytes) -> bool:
        self.calls += 1
        self._last = self.segments.get(self.calls, [])
        return self.calls in self.segments

    def Result(self) -> str:
        return self._render(self._last)

    def PartialResult(self) -> str:
        return json.dumps({"partial": ""})

    def FinalResult(self) -> str:
        return self._render(self.closing)


def fake_vosk_module(recognizers: list[FakeRecognizer]) -> SimpleNamespace:
    """A ``vosk`` module whose ``KaldiRecognizer`` hands out the given recognisers in order."""
    queue = list(recognizers)

    def kaldi_recognizer(model: object, rate: int) -> FakeRecognizer:
        return queue.pop(0)

    return SimpleNamespace(KaldiRecognizer=kaldi_recognizer)
