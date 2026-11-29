"""The secondary recogniser can never hurt the turn: its failures switch the alternatives off and
nothing else, and a turn that closes leaves no secondary behind.

The recognisers are the stand-ins of ``tests/support/fake_vosk.py``; the session under test is real."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest

import app.voice.stt as stt
from tests.support.fake_vosk import SECRET_TEXT, FakeRecognizer
from tests.support.stt_turns import (
    FRAME,
    HELLO,
    PRIMARY_ONE,
    SEG_ONE,
    SEG_TWO,
    TOP,
    TURN,
    feed_until_turn_end,
    install,
    run_turn,
    two_segment_primary,
    without_alts,
)

FRAMES = 12


def warnings_of(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.fixture
def pool() -> Iterator[ThreadPoolExecutor]:
    with ThreadPoolExecutor(2) as executor:
        yield executor


async def primary_only_events(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> list[dict[str, object]]:
    """What the same frames give with the feature off."""
    install(monkeypatch, [two_segment_primary()], limit=0)
    return await run_turn(pool, FRAMES)


def assert_primary_untouched(events: list[dict[str, object]], off: list[dict[str, object]]) -> None:
    assert without_alts(events) == without_alts(off)
    assert events[-1]["text"] == TOP
    assert events[-1]["alts"] == []


# --- a secondary that fails --------------------------------------------------------------------


async def test_a_secondary_that_cannot_be_built_leaves_the_primary_events_intact(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor, caplog: pytest.LogCaptureFixture
) -> None:
    off = await primary_only_events(monkeypatch, pool)
    caplog.clear()
    install(monkeypatch, [two_segment_primary(), RuntimeError(SECRET_TEXT)])
    events = await run_turn(pool, FRAMES)
    assert_primary_untouched(events, off)
    logged = warnings_of(caplog)
    assert len(logged) == 1 and "RuntimeError" in logged[0]


async def test_a_secondary_that_fails_on_a_frame_switches_the_alts_off_for_the_turn(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor, caplog: pytest.LogCaptureFixture
) -> None:
    off = await primary_only_events(monkeypatch, pool)
    caplog.clear()
    secondary = FakeRecognizer({3: SEG_ONE, 9: SEG_TWO}, fail_on_accept=5)
    install(monkeypatch, [two_segment_primary(), secondary])
    events = await run_turn(pool, FRAMES)
    # the first segment was heard before the failure, and still no alternative is sent
    assert_primary_untouched(events, off)
    assert secondary.calls == 5  # never fed again, and not asked for its last result
    assert not secondary.closed
    logged = warnings_of(caplog)
    assert len(logged) == 1 and "RuntimeError" in logged[0]


async def test_a_secondary_that_fails_when_the_turn_closes_leaves_the_primary_events_intact(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor, caplog: pytest.LogCaptureFixture
) -> None:
    off = await primary_only_events(monkeypatch, pool)
    caplog.clear()
    secondary = FakeRecognizer({3: SEG_ONE, 9: SEG_TWO}, closing=SEG_ONE, fail_on_close=True)
    install(monkeypatch, [two_segment_primary(), secondary])
    events = await run_turn(pool, FRAMES)
    assert_primary_untouched(events, off)
    logged = warnings_of(caplog)
    assert len(logged) == 1 and "RuntimeError" in logged[0]


async def test_the_log_of_a_failing_secondary_names_the_class_and_never_the_text(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor, caplog: pytest.LogCaptureFixture
) -> None:
    install(monkeypatch, [two_segment_primary(), FakeRecognizer({3: SEG_ONE}, fail_on_accept=4)])
    await run_turn(pool, FRAMES)
    assert "RuntimeError" in caplog.text
    assert "SECRET-WORDS" not in caplog.text
    assert PRIMARY_ONE not in caplog.text and SEG_ONE[1] not in caplog.text


async def test_the_next_turn_of_the_session_tries_the_secondary_again(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(
        monkeypatch,
        [
            two_segment_primary(),
            FakeRecognizer({3: SEG_ONE}, fail_on_accept=2),
            two_segment_primary(),
            FakeRecognizer({3: SEG_ONE, 9: SEG_TWO}),
        ],
    )
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    ends = []
    for _ in range(2):
        await session.control(TURN)
        _, events = await feed_until_turn_end(session)
        ends.append(events[-1])
    assert ends[0]["alts"] == []
    assert ends[1]["alts"] == [f"{a} {b}" for a, b in zip(SEG_ONE[1:], SEG_TWO[1:], strict=True)]


async def test_a_failure_of_the_primary_is_still_raised(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [FakeRecognizer(fail_on_accept=1, name="primary"), FakeRecognizer()])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    with pytest.raises(RuntimeError):
        await session.feed(FRAME)


async def test_a_primary_that_cannot_be_built_is_still_raised(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [RuntimeError(SECRET_TEXT), FakeRecognizer()])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    with pytest.raises(RuntimeError):
        await session.control(TURN)
    assert not session.turn_open


# --- the turn closes and no secondary stays behind ---------------------------------------------


async def test_a_turn_that_ends_in_silence_closes_both_recognisers(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    primary, secondary = two_segment_primary(), FakeRecognizer({3: SEG_ONE, 9: SEG_TWO})
    install(monkeypatch, [primary, secondary])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    _, events = await feed_until_turn_end(session)
    assert events[-1]["reason"] == "silence"
    assert (primary.closed, secondary.closed) == (True, True)
    assert not session.turn_open
    assert await session.control({"t": "end_turn"}) == []


async def test_a_turn_ended_by_the_client_closes_both_and_the_secondary_closing_result_counts(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    primary = FakeRecognizer(closing=[PRIMARY_ONE], name="primary")
    secondary = FakeRecognizer(closing=SEG_ONE)
    install(monkeypatch, [primary, secondary])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    events = await session.control({"t": "end_turn"})
    assert [e["t"] for e in events] == ["final", "turn_end"]
    assert events[-1] == {
        "t": "turn_end",
        "text": PRIMARY_ONE,
        "reason": "client",
        "alts": SEG_ONE[1:],
    }
    assert (primary.closed, secondary.closed) == (True, True)


async def test_a_new_turn_closes_the_open_one_with_its_secondary_and_builds_a_fresh_pair(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    first = [FakeRecognizer({1: [PRIMARY_ONE]}, name="primary"), FakeRecognizer({1: SEG_ONE})]
    second = [FakeRecognizer(name="primary"), FakeRecognizer()]
    module = install(monkeypatch, [*first, *second])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    await session.feed(FRAME)
    events = await session.control(TURN)  # the client starts the next turn without ending this one
    assert events[-1] == {
        "t": "turn_end",
        "text": PRIMARY_ONE,
        "reason": "client",
        "alts": SEG_ONE[1:],
    }
    assert all(recognizer.closed for recognizer in first)
    assert module.created == [*first, *second]
    assert session.turn_open
    events = await session.control({"t": "end_turn"})
    assert events == [{"t": "turn_end", "text": "", "reason": "client", "alts": []}]


async def test_closing_the_session_between_turns_is_harmless(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    install(monkeypatch, [two_segment_primary(), FakeRecognizer({3: SEG_ONE})])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    await feed_until_turn_end(session)
    session.close()
    session.close()
    assert not session.turn_open


async def test_a_turn_closed_while_a_frame_runs_leaves_no_secondary_behind(
    monkeypatch: pytest.MonkeyPatch, pool: ThreadPoolExecutor
) -> None:
    entered, release = threading.Event(), threading.Event()

    def hold_the_first_frame(call: int) -> None:
        if call == 1:
            entered.set()
            assert release.wait(10), "the frame was never let go"

    stale = FakeRecognizer({1: SEG_ONE}, name="stale-secondary")
    first = [
        FakeRecognizer({1: [PRIMARY_ONE]}, name="primary", on_accept=hold_the_first_frame),
        stale,
    ]
    second = [FakeRecognizer({2: ["नमस्ते"]}), FakeRecognizer({2: ["नमस्ते", "नमस्ते जी"]})]
    install(monkeypatch, [*first, *second])
    session = stt.Session(object(), pool)
    await session.control(HELLO)
    await session.control(TURN)
    running = asyncio.create_task(session.feed(FRAME))
    assert await asyncio.to_thread(entered.wait, 10), "the frame never started"
    session.close()  # the socket went away while the recogniser was busy
    release.set()
    assert await running == []
    assert not session.turn_open
    assert await session.control({"t": "end_turn"}) == []
    assert not any(recognizer.closed for recognizer in first)  # no result asked of the dead turn
    # the dead turn's segment did not stay behind: the next turn starts clean
    await session.control(TURN)
    _, events = await feed_until_turn_end(session)
    assert events[-1] == {"t": "turn_end", "text": "नमस्ते", "reason": "silence", "alts": ["नमस्ते जी"]}
