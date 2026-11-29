"""Helpers for driving a speech session with scripted recognisers (``tests/support/fake_vosk.py``).

Shared by the N-best tests: the scenario texts, a pool that counts executor hops, the installation of
a fake ``vosk`` module behind the real ``_new_recognizer``, and functions that run one turn.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any, TypeVar

import pytest

import app.voice.stt as stt
from tests.support.fake_vosk import FakeRecognizer, fake_vosk_module

T = TypeVar("T")
FRAME = bytes(3200)  # 100 ms of silence
HELLO = {"t": "hello", "v": 1, "rate": 16000}
TURN = {"t": "turn", "mode": "report"}
PRIMARY_ONE = "बीपी एक सौ बीस"
PRIMARY_TWO = "खून आ रहा है"
TOP = f"{PRIMARY_ONE} {PRIMARY_TWO}"
# What the secondary hears for the same two segments: its best hypothesis is the primary's text.
SEG_ONE = [PRIMARY_ONE, "बीपी एक सौ बीस है", "बीबी एक सौ बीस", "बीपी एक सौ साठ", "बी पी एक सौ बीस"]
SEG_TWO = [PRIMARY_TWO, "खून आ रहा", "खूब आ रहा है", "खून आना है", "जून आ रहा है"]
SILENCE_FRAME = 20  # a report ends 1800 ms after its last text: 200 ms + 1800 ms = frame 20


class CountingPool(ThreadPoolExecutor):
    """A pool that counts the calls handed to it: one call is one hop of the event loop."""

    def __init__(self, workers: int) -> None:
        super().__init__(workers)
        self.hops = 0

    def submit(self, fn: Callable[..., T], /, *args: Any, **kwargs: Any) -> Future[T]:
        self.hops += 1
        return super().submit(fn, *args, **kwargs)


def install(
    monkeypatch: pytest.MonkeyPatch,
    recognizers: Sequence[FakeRecognizer | Exception],
    *,
    limit: int = 5,
) -> SimpleNamespace:
    """Put scripted recognisers behind the real ``_new_recognizer``: the fake ``vosk`` module."""
    module = fake_vosk_module(recognizers)
    monkeypatch.setitem(sys.modules, "vosk", module)
    monkeypatch.setattr(stt, "NBEST_ALTERNATIVES", limit)
    return module


def two_segment_primary() -> FakeRecognizer:
    """A primary that gives partials, and a final at the third and the ninth frame."""
    return FakeRecognizer(
        {3: [PRIMARY_ONE], 9: [PRIMARY_TWO]},
        partials={1: "बीपी", 2: "बीपी एक", 6: "खून", 7: "खून आ"},
        name="primary",
    )


def one_segment(top: str, hypotheses: Sequence[str]) -> list[FakeRecognizer]:
    """A primary that hears ``top`` and a secondary that hears ``hypotheses``, both at call 2."""
    return [FakeRecognizer({2: [top]}, name="primary"), FakeRecognizer({2: hypotheses})]


async def run_turn(
    pool: ThreadPoolExecutor, frames: int, *, end_turn: bool = False
) -> list[dict[str, Any]]:
    """Stream ``frames`` silent frames and four more seconds of pad through a fresh session."""
    events = await stt.process_audio(
        object(), FRAME * frames, "report", pool=pool, pad_ms=4000, end_turn=end_turn
    )
    assert events[-1]["t"] == "turn_end", events
    return events


async def feed_until_turn_end(session: stt.Session) -> tuple[int, list[dict[str, Any]]]:
    """Feed silent frames until the turn ends. Returns the number of frames and the events of the
    last one (the turn_end is its last event)."""
    for count in range(1, 200):
        events = await session.feed(FRAME)
        if events and events[-1]["t"] == "turn_end":
            return count, events
    raise AssertionError("the turn never ended")


async def frames_until_turn_end(pool: ThreadPoolExecutor) -> int:
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    count, _ = await feed_until_turn_end(session)
    return count


def without_alts(events: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The events with the ``alts`` of a turn_end taken out: what the primary alone decides."""
    return [{k: v for k, v in e.items() if k != "alts"} for e in events]
