"""N-best hypotheses in the speech session: two recognisers per turn.

The primary recogniser is the one the app always had: it alone gives the partial and final events,
the word confidences, the text of the turn and the clock input. The secondary one (only while
``NBEST_ALTERNATIVES`` is above 0) listens to the same frames and gives the ``alts`` of ``turn_end``.

The recognisers are stand-ins that speak both JSON shapes of Vosk (``tests/support/fake_vosk.py``);
the session, the result parsing and the turn clock under test are the real ones. The failures of the
secondary and the closing of a turn are in ``test_stt_nbest_isolation.py``."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest

import app.voice.stt as stt
from tests.support.fake_vosk import FakeRecognizer
from tests.support.stt_turns import (
    HELLO,
    PRIMARY_ONE,
    PRIMARY_TWO,
    SEG_ONE,
    SEG_TWO,
    SILENCE_FRAME,
    TOP,
    TURN,
    CountingPool,
    feed_until_turn_end,
    frames_until_turn_end,
    install,
    one_segment,
    run_turn,
    two_segment_primary,
    without_alts,
)


@pytest.fixture
def pool() -> Iterator[CountingPool]:
    with CountingPool(2) as executor:
        yield executor


# --- the constants and the two recognisers -----------------------------------------------------


def test_the_constants() -> None:
    assert stt.NBEST_ALTERNATIVES == 5
    assert stt.MAX_TURN_ALTS == 4
    assert stt.ALT_MAX_CHARS == 2000


async def test_the_primary_is_asked_for_words_and_the_secondary_for_alternatives(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    primary, secondary = one_segment(PRIMARY_ONE, SEG_ONE)
    module = install(monkeypatch, [primary, secondary])
    await run_turn(pool, 2)
    assert module.created == [primary, secondary]
    assert (primary.words, primary.max_alternatives) == (True, 0)
    assert (secondary.words, secondary.max_alternatives) == (False, stt.NBEST_ALTERNATIVES)


async def test_zero_builds_no_secondary_recogniser(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor, caplog: pytest.LogCaptureFixture
) -> None:
    primary = FakeRecognizer({2: [PRIMARY_ONE]}, name="primary")
    module = install(monkeypatch, [primary], limit=0)
    end = (await run_turn(pool, 2))[-1]
    assert module.created == [primary]
    assert (primary.words, primary.max_alternatives) == (True, 0)
    assert end == {"t": "turn_end", "text": PRIMARY_ONE, "reason": "silence", "alts": []}
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


async def test_the_secondary_gets_the_same_frames_primary_first_in_one_hop_per_frame(
    monkeypatch: pytest.MonkeyPatch, pool: CountingPool
) -> None:
    trace: list[str] = []
    primary = FakeRecognizer({2: [PRIMARY_ONE]}, name="primary", trace=trace)
    secondary = FakeRecognizer({2: SEG_ONE}, name="secondary", trace=trace)
    install(monkeypatch, [primary, secondary])
    frames = await frames_until_turn_end(pool)
    expected = [f"{name}:{n}" for n in range(1, frames + 1) for name in ("primary", "secondary")]
    assert trace == expected
    # one hop to build the turn, one per frame, one to close the turn
    assert pool.hops == frames + 2


async def test_a_turn_costs_the_same_hops_with_the_feature_on_or_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counts = []
    for limit, recognizers in (
        (5, [FakeRecognizer({2: [PRIMARY_ONE]}), FakeRecognizer({2: SEG_ONE})]),
        (0, [FakeRecognizer({2: [PRIMARY_ONE]})]),
    ):
        install(monkeypatch, recognizers, limit=limit)
        with CountingPool(2) as pool:
            await frames_until_turn_end(pool)
            counts.append(pool.hops)
    assert counts[0] == counts[1]


# --- the primary alone decides the events ------------------------------------------------------


async def test_the_primary_events_are_identical_with_the_feature_on_and_off(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [two_segment_primary(), FakeRecognizer({3: SEG_ONE, 9: SEG_TWO})])
    on = await run_turn(pool, 12)
    install(monkeypatch, [two_segment_primary()], limit=0)
    off = await run_turn(pool, 12)
    kinds = {event["t"] for event in on}
    assert kinds == {"partial", "final", "turn_end"}
    assert json.dumps(without_alts(on), ensure_ascii=False) == json.dumps(
        without_alts(off), ensure_ascii=False
    )
    assert (on[-1]["text"], on[-1]["reason"]) == (TOP, off[-1]["reason"])
    assert off[-1]["alts"] == []


async def test_a_secondary_that_hears_something_else_does_not_change_the_primary_events(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    """Its segments end at other frames and its text is different: none of it reaches the events."""
    other = FakeRecognizer({1: ["क ख"], 4: ["ग घ"], 11: ["च छ"]}, closing=["ज झ"])
    install(monkeypatch, [two_segment_primary(), other])
    on = await run_turn(pool, 12)
    install(monkeypatch, [two_segment_primary()], limit=0)
    off = await run_turn(pool, 12)
    assert without_alts(on) == without_alts(off)
    assert on[-1]["text"] == TOP


async def test_the_final_event_keeps_its_word_confidences_with_the_feature_on(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    primary, secondary = one_segment(PRIMARY_ONE, SEG_ONE)
    install(monkeypatch, [primary, secondary])
    final = next(e for e in await run_turn(pool, 2) if e["t"] == "final")
    assert final == {
        "t": "final",
        "text": PRIMARY_ONE,
        "words": [{"w": word, "c": 0.9} for word in PRIMARY_ONE.split()],
    }


async def test_the_turn_text_is_the_primary_text_even_when_the_secondary_best_differs(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, one_segment("बीपी एक सौ बीस", ["बीपी एक सौ साठ", "बीपी एक सौ बीस"]))
    events = await run_turn(pool, 2)
    finals = [e for e in events if e["t"] == "final"]
    assert [e["text"] for e in finals] == ["बीपी एक सौ बीस"]
    assert events[-1]["text"] == "बीपी एक सौ बीस"


async def test_endpointing_ends_the_turn_at_the_same_frame_with_the_feature_on_or_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The clock reads the primary only: a secondary that segments elsewhere does not move it."""
    other = FakeRecognizer({5: SEG_TWO, 15: SEG_ONE})
    install(monkeypatch, [FakeRecognizer({2: [PRIMARY_ONE]}), other])
    with ThreadPoolExecutor(1) as pool:
        on = await frames_until_turn_end(pool)
    install(monkeypatch, [FakeRecognizer({2: [PRIMARY_ONE]})], limit=0)
    with ThreadPoolExecutor(1) as pool:
        off = await frames_until_turn_end(pool)
    assert on == off == SILENCE_FRAME


# --- the alternatives of a turn come from the secondary ----------------------------------------


async def test_a_one_segment_turn_carries_the_other_hypotheses_as_alts(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, one_segment(PRIMARY_ONE, SEG_ONE))
    end = (await run_turn(pool, 2))[-1]
    assert end == {"t": "turn_end", "text": PRIMARY_ONE, "reason": "silence", "alts": SEG_ONE[1:]}


async def test_the_best_hypothesis_of_the_secondary_is_an_alternative_when_it_differs(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    heard = ["बीबी एक सौ बीस", PRIMARY_ONE, "बीपी एक सौ साठ", "बीपी एक सौ बीस है", "बी पी एक सौ बीस"]
    install(monkeypatch, one_segment(PRIMARY_ONE, heard))
    end = (await run_turn(pool, 2))[-1]
    assert end["text"] == PRIMARY_ONE
    # the rank-1 hypothesis equals the turn text and is dropped; four alternatives stay
    assert end["alts"] == [heard[0], heard[2], heard[3], heard[4]]


async def test_a_string_equal_to_the_turn_text_is_never_an_alternative(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, one_segment(PRIMARY_ONE, [PRIMARY_ONE, PRIMARY_ONE, PRIMARY_ONE]))
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == []


async def test_alternative_k_joins_the_kth_hypothesis_of_each_segment(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [two_segment_primary(), FakeRecognizer({3: SEG_ONE, 9: SEG_TWO})])
    end = (await run_turn(pool, 12))[-1]
    assert end["text"] == TOP
    assert end["alts"] == [f"{a} {b}" for a, b in zip(SEG_ONE[1:], SEG_TWO[1:], strict=True)]


async def test_the_result_that_closes_the_turn_counts_as_a_segment_of_the_secondary(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    primary = FakeRecognizer({2: [PRIMARY_ONE]}, closing=[PRIMARY_TWO], name="primary")
    secondary = FakeRecognizer({2: SEG_ONE}, closing=SEG_TWO)
    install(monkeypatch, [primary, secondary])
    end = (await run_turn(pool, 2, end_turn=False))[-1]
    assert end["text"] == TOP
    assert end["alts"] == [f"{a} {b}" for a, b in zip(SEG_ONE[1:], SEG_TWO[1:], strict=True)]


async def test_a_segment_with_fewer_hypotheses_adds_nothing_to_the_alternatives_it_lacks(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    short = ["बुखार है", "बुखार"]  # two hypotheses only
    primary = FakeRecognizer({2: [short[0]], 5: [PRIMARY_TWO]}, name="primary")
    install(monkeypatch, [primary, FakeRecognizer({2: short, 5: SEG_TWO})])
    end = (await run_turn(pool, 5))[-1]
    assert end["alts"] == [f"{short[1]} {SEG_TWO[1]}", SEG_TWO[2], SEG_TWO[3], SEG_TWO[4]]


async def test_empty_hypotheses_are_dropped(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    top = "बीपी हाई है"
    install(monkeypatch, one_segment(top, [top, "", top, "बीबी हाई है"]))
    end = (await run_turn(pool, 2))[-1]
    assert end["text"] == top
    assert end["alts"] == ["बीबी हाई है"]


async def test_two_equal_alternatives_of_different_ranks_come_once(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, one_segment("क ख", ["क ख", "क ग", "क घ", "क ग", "क घ"]))
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == ["क ग", "क घ"]


async def test_an_alternative_is_cut_at_2000_characters(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    long_word = "अ" * 3000
    install(monkeypatch, one_segment("छोटा", ["छोटा", long_word]))
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == [long_word[:2000]]


async def test_at_most_four_alternatives_even_when_the_recogniser_gives_more(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    many = [f"शब्द {n}" for n in range(8)]
    install(monkeypatch, one_segment("और बात", many), limit=8)
    end = (await run_turn(pool, 2))[-1]
    assert end["alts"] == many[:4]


async def test_a_turn_with_nothing_said_has_no_alts(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [FakeRecognizer(name="primary"), FakeRecognizer()])
    end = (await run_turn(pool, 2, end_turn=True))[-1]
    assert end == {"t": "turn_end", "text": "", "reason": "client", "alts": []}


async def test_a_turn_the_primary_heard_nothing_in_has_no_alts_even_if_the_secondary_did(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [FakeRecognizer(name="primary"), FakeRecognizer({2: SEG_ONE})])
    end = (await run_turn(pool, 2, end_turn=True))[-1]
    assert (end["text"], end["alts"]) == ("", [])


async def test_the_alts_of_one_turn_do_not_leak_into_the_next(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(
        monkeypatch,
        [
            FakeRecognizer({2: [PRIMARY_ONE]}),
            FakeRecognizer({2: SEG_ONE}),
            FakeRecognizer({2: ["नमस्ते"]}),
            FakeRecognizer({2: ["नमस्ते"]}),
        ],
    )
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    ends = []
    for _ in range(2):
        await session.control(TURN)
        _, events = await feed_until_turn_end(session)
        ends.append(events[-1])
    assert ends[0]["alts"] == SEG_ONE[1:]
    assert (ends[1]["text"], ends[1]["alts"]) == ("नमस्ते", [])


# --- turn_alternatives on its own --------------------------------------------------------------


def test_turn_alternatives_of_no_segments_is_empty() -> None:
    assert stt.turn_alternatives([], "कुछ") == []


def test_turn_alternatives_of_an_empty_turn_text_is_empty() -> None:
    assert stt.turn_alternatives([["क", "ख"]], "") == []


def test_turn_alternatives_starts_at_the_best_hypothesis() -> None:
    assert stt.turn_alternatives([["क ख", "क ग"]], "क घ") == ["क ख", "क ग"]


def test_turn_alternatives_does_not_compare_a_cut_string_with_the_turn_text() -> None:
    long_text = "अ" * 2500
    assert stt.turn_alternatives([[long_text]], long_text) == []
