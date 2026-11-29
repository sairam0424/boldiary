"""N-best hypotheses in the speech session: the result shape with alternatives on, the alternatives
of a turn, and the kill switch (``NBEST_ALTERNATIVES = 0``).

The recogniser is a stand-in that speaks both JSON shapes of Vosk (``tests/support/fake_vosk.py``);
the session, the result parsing and the turn clock under test are the real ones."""

from __future__ import annotations

import sys
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor

import pytest

import app.voice.stt as stt
from tests.support.fake_vosk import FakeRecognizer, fake_vosk_module

FRAME = bytes(3200)  # 100 ms of silence
HELLO = {"t": "hello", "v": 1, "rate": 16000}
SEG_ONE = [
    "बीपी एक सौ बीस",
    "बीपी एक सौ बीस है",
    "बीबी एक सौ बीस",
    "बीपी एक सौ साठ",
    "बी पी एक सौ बीस",
]
SEG_TWO = ["खून आ रहा है", "खून आ रहा", "खूब आ रहा है", "खून आना है", "जून आ रहा है"]
TOP = "बीपी एक सौ बीस खून आ रहा है"
SILENCE_FRAME = 20  # a report ends 1800 ms after its last text: 200 ms + 1800 ms = frame 20


@pytest.fixture
def pool() -> Iterator[ThreadPoolExecutor]:
    with ThreadPoolExecutor(1) as executor:
        yield executor


def install(
    monkeypatch: pytest.MonkeyPatch,
    *,
    segments: dict[int, Sequence[str]],
    closing: Sequence[str] = (),
    limit: int = 5,
) -> FakeRecognizer:
    """Put a scripted recogniser behind the real ``_new_recognizer`` (the fake ``vosk`` module)."""
    recognizer = FakeRecognizer(segments, closing)
    monkeypatch.setitem(sys.modules, "vosk", fake_vosk_module([recognizer]))
    monkeypatch.setattr(stt, "NBEST_ALTERNATIVES", limit)
    return recognizer


async def run_turn(
    pool: ThreadPoolExecutor, frames: int, *, end_turn: bool = False
) -> list[dict[str, object]]:
    """Stream ``frames`` silent frames and four more seconds of pad through a fresh session."""
    events = await stt.process_audio(
        object(), FRAME * frames, "report", pool=pool, pad_ms=4000, end_turn=end_turn
    )
    assert events[-1]["t"] == "turn_end", events
    return events


async def frames_until_turn_end(pool: ThreadPoolExecutor) -> int:
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control({"t": "turn", "mode": "report"})
    for count in range(1, 200):
        events = await session.feed(FRAME)
        if events and events[-1]["t"] == "turn_end":
            return count
    raise AssertionError("the turn never ended")


# --- the recogniser is asked for alternatives --------------------------------------------------


def test_the_constants() -> None:
    assert stt.NBEST_ALTERNATIVES == 5
    assert stt.MAX_TURN_ALTS == 4
    assert stt.ALT_MAX_CHARS == 2000


def test_a_new_recogniser_is_asked_for_alternatives_when_the_constant_is_above_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recognizer = install(monkeypatch, segments={})
    assert stt._new_recognizer(object()) is recognizer
    assert recognizer.max_alternatives == 5
    assert recognizer.words is True


def test_a_new_recogniser_is_left_alone_when_the_constant_is_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recognizer = install(monkeypatch, segments={}, limit=0)
    stt._new_recognizer(object())
    assert recognizer.max_alternatives == 0
    assert recognizer.words is True


# --- the alternatives of a turn ----------------------------------------------------------------


async def test_a_one_segment_turn_carries_its_other_hypotheses_as_alts(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: SEG_ONE})
    end = (await run_turn(pool, 2))[-1]
    assert end == {"t": "turn_end", "text": SEG_ONE[0], "reason": "silence", "alts": SEG_ONE[1:]}


async def test_alternative_k_of_a_turn_joins_the_kth_alternative_of_each_segment(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: SEG_ONE, 6: SEG_TWO})
    end = (await run_turn(pool, 6))[-1]
    assert end["text"] == TOP
    assert end["alts"] == [f"{a} {b}" for a, b in zip(SEG_ONE[1:], SEG_TWO[1:], strict=True)]


async def test_the_result_that_closes_the_turn_counts_as_a_segment(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: SEG_ONE}, closing=SEG_TWO)
    end = (await run_turn(pool, 2, end_turn=False))[-1]
    assert end["text"] == TOP
    assert end["alts"] == [f"{a} {b}" for a, b in zip(SEG_ONE[1:], SEG_TWO[1:], strict=True)]


async def test_a_segment_with_fewer_hypotheses_adds_nothing_to_the_alternatives_it_lacks(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    short = ["बुखार है", "बुखार"]  # two hypotheses only
    install(monkeypatch, segments={2: short, 5: SEG_TWO})
    end = (await run_turn(pool, 5))[-1]
    assert end["alts"] == [f"{short[1]} {SEG_TWO[1]}", SEG_TWO[2], SEG_TWO[3], SEG_TWO[4]]


async def test_empty_and_top_equal_hypotheses_are_dropped(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    top = "बीपी हाई है"
    install(monkeypatch, segments={2: [top, "", top, top, "बीबी हाई है"]})
    end = (await run_turn(pool, 2))[-1]
    assert end["text"] == top
    assert end["alts"] == ["बीबी हाई है"]


async def test_two_equal_alternatives_of_different_ranks_come_once(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: ["क ख", "क ग", "क घ", "क ग", "क घ"]})
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == ["क ग", "क घ"]


async def test_an_alternative_is_cut_at_2000_characters(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    long_word = "अ" * 3000
    install(monkeypatch, segments={2: ["छोटा", long_word]})
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == [long_word[:2000]]


async def test_at_most_four_alternatives_even_when_the_recogniser_gives_more(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    many = [f"शब्द {n}" for n in range(8)]
    install(monkeypatch, segments={2: many}, limit=8)
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == many[1:5]


async def test_a_turn_with_nothing_said_has_no_alts(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={})
    end = (await run_turn(pool, 2, end_turn=True))[-1]
    assert end == {"t": "turn_end", "text": "", "reason": "client", "alts": []}


async def test_the_alts_of_one_turn_do_not_leak_into_the_next(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    monkeypatch.setitem(
        sys.modules,
        "vosk",
        fake_vosk_module([FakeRecognizer({2: SEG_ONE}), FakeRecognizer({2: ["नमस्ते"]})]),
    )
    monkeypatch.setattr(stt, "NBEST_ALTERNATIVES", 5)
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    ends = []
    for _ in range(2):
        await session.control({"t": "turn", "mode": "report"})
        events: list[dict[str, object]] = []
        while not events or events[-1]["t"] != "turn_end":
            events = await session.feed(FRAME)
        ends.append(events[-1])
    assert ends[0]["alts"] == SEG_ONE[1:]
    assert (ends[1]["text"], ends[1]["alts"]) == ("नमस्ते", [])


# --- the top hypothesis is alternatives[0] -----------------------------------------------------


async def test_a_final_event_takes_its_text_from_the_first_alternative(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: SEG_ONE})
    finals = [e for e in await run_turn(pool, 2) if e["t"] == "final"]
    assert [e["text"] for e in finals] == [SEG_ONE[0]]


async def test_a_final_event_has_no_word_confidence_because_the_recogniser_gives_none(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    """Vosk's N-best entries carry no ``conf``. A made-up 0.0 would turn every sign into a
    low-confidence check, so the list of words stays empty instead."""
    install(monkeypatch, segments={2: SEG_ONE})
    final = next(e for e in await run_turn(pool, 2) if e["t"] == "final")
    assert final["words"] == []


async def test_a_result_with_a_top_level_text_still_reads_when_alternatives_are_on(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    """A recogniser that answers in the plain shape (an old stand-in, a build without N-best)."""
    recognizer = FakeRecognizer({2: SEG_ONE})
    monkeypatch.setattr(stt, "_new_recognizer", lambda model: recognizer)
    end = (await run_turn(pool, 2))[-1]
    assert (end["text"], end["alts"]) == (SEG_ONE[0], [])


async def test_endpointing_ends_the_turn_at_the_same_frame_with_alternatives_on_or_off(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: SEG_ONE}, limit=5)
    on = await frames_until_turn_end(pool)
    install(monkeypatch, segments={2: SEG_ONE}, limit=0)
    off = await frames_until_turn_end(pool)
    assert on == off == SILENCE_FRAME


# --- off: today's exact behaviour --------------------------------------------------------------


async def test_with_the_constant_at_zero_the_events_are_todays_plus_an_empty_alts(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, segments={2: SEG_ONE, 6: SEG_TWO}, limit=0)
    events = await run_turn(pool, 6)
    finals = [e for e in events if e["t"] == "final"]
    assert [e["text"] for e in finals] == [SEG_ONE[0], SEG_TWO[0]]
    assert finals[0]["words"] == [{"w": word, "c": 0.9} for word in SEG_ONE[0].split()]
    assert events[-1] == {"t": "turn_end", "text": TOP, "reason": "silence", "alts": []}
