"""A stand-in for a Vosk recogniser that answers with scripted hypotheses.

It speaks the two JSON shapes of the real recogniser (checked against the Vosk 0.3.45 source):
without ``SetMaxAlternatives`` a result is ``{"text", "result": [{"word", "conf", ...}]}`` (the
``result`` list only after ``SetWords(True)``), and with it a result is
``{"alternatives": [{"text", "confidence", "result": [{"word", "start", "end"}]}]}``: no top-level
``text`` and no word confidence. The shape follows what the code under test asked for, so a
recogniser built for the plain shape cannot be read as an N-best one by mistake. Nothing here needs
the Vosk model or its wheel.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from types import SimpleNamespace

WORD_SECONDS = 0.3
WORD_CONFIDENCE = 0.9
EMPTY_ALTERNATIVES = '{"alternatives" : [{"text": "", "confidence" : 1.0}] }'
SECRET_TEXT = "SECRET-WORDS the nurse said"  # what a failing recogniser puts in its message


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


def plain_result(text: str, *, words: bool) -> str:
    """A result as Vosk gives it with no alternatives asked for."""
    if not text:
        return json.dumps({"text": ""})
    body: dict[str, object] = {"text": text}
    if words:
        body["result"] = word_items(text, conf=WORD_CONFIDENCE)
    return json.dumps(body, ensure_ascii=False)


def alternatives_result(hypotheses: Sequence[str], limit: int, *, words: bool) -> str:
    """A result as Vosk gives it after ``SetMaxAlternatives(limit)``: the best ``limit`` paths."""
    chosen = list(hypotheses)[:limit]
    if not chosen:
        return EMPTY_ALTERNATIVES
    entries = []
    for rank, text in enumerate(chosen):
        entry: dict[str, object] = {"confidence": 300.0 - rank, "text": text}
        if words:
            entry["result"] = word_items(text, conf=None)
        entries.append(entry)
    return json.dumps({"alternatives": entries}, ensure_ascii=False)


class FakeRecognizer:
    """A scripted ``KaldiRecognizer``.

    ``finals`` maps the number of an ``AcceptWaveform`` call (the first is 1) to the hypotheses of
    the final result it returns, best first; a plain recogniser gives the first one. ``closing`` is
    what ``FinalResult`` returns, ``partials`` what ``PartialResult`` returns after a call that did
    not end a segment. ``fail_on_accept`` makes that call raise, ``fail_on_close`` makes
    ``FinalResult`` raise, and ``on_accept(call)`` runs inside every ``AcceptWaveform``.
    Every call is appended to ``trace`` (shared between recognisers) as ``name:call``."""

    def __init__(
        self,
        finals: Mapping[int, Sequence[str]] | None = None,
        closing: Sequence[str] = (),
        *,
        partials: Mapping[int, str] | None = None,
        name: str = "recognizer",
        trace: list[str] | None = None,
        fail_on_accept: int | None = None,
        fail_on_close: bool = False,
        on_accept: Callable[[int], None] | None = None,
    ) -> None:
        self.finals = {call: list(texts) for call, texts in (finals or {}).items()}
        self.closing = list(closing)
        self.partials = dict(partials or {})
        self.name = name
        self.trace = trace if trace is not None else []
        self.fail_on_accept = fail_on_accept
        self.fail_on_close = fail_on_close
        self.on_accept = on_accept
        self.max_alternatives = 0
        self.words = False
        self.calls = 0
        self.closed = False
        self._last: list[str] = []

    def SetWords(self, enabled: bool) -> None:
        self.words = enabled

    def SetMaxAlternatives(self, limit: int) -> None:
        self.max_alternatives = limit

    def _render(self, hypotheses: Sequence[str]) -> str:
        if self.max_alternatives > 0:
            return alternatives_result(hypotheses, self.max_alternatives, words=self.words)
        return plain_result(hypotheses[0] if hypotheses else "", words=self.words)

    def AcceptWaveform(self, frame: bytes) -> bool:
        self.calls += 1
        self.trace.append(f"{self.name}:{self.calls}")
        if self.on_accept is not None:
            self.on_accept(self.calls)
        if self.fail_on_accept == self.calls:
            raise RuntimeError(SECRET_TEXT)
        self._last = self.finals.get(self.calls, [])
        return self.calls in self.finals

    def Result(self) -> str:
        return self._render(self._last)

    def PartialResult(self) -> str:
        return json.dumps({"partial": self.partials.get(self.calls, "")}, ensure_ascii=False)

    def FinalResult(self) -> str:
        self.closed = True
        if self.fail_on_close:
            raise RuntimeError(SECRET_TEXT)
        return self._render(self.closing)


def fake_vosk_module(recognizers: Sequence[FakeRecognizer | Exception]) -> SimpleNamespace:
    """A ``vosk`` module whose ``KaldiRecognizer`` hands out the given recognisers in order (an
    exception in the list is raised instead). ``created`` lists those handed out so far, and an
    empty list means no recogniser was built. Asking for more than were given is an error."""
    queue = list(recognizers)
    created: list[FakeRecognizer] = []

    def kaldi_recognizer(model: object, rate: int) -> FakeRecognizer:
        if not queue:
            raise AssertionError("the code under test built more recognisers than were scripted")
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        created.append(item)
        return item

    return SimpleNamespace(KaldiRecognizer=kaldi_recognizer, created=created)
