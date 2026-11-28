import pytest

from app.voice.turnclock import TurnClock


def _clock(mode: str = "report", **kw: float) -> TurnClock:
    return TurnClock(mode, **kw)


def test_ends_exactly_at_end_ms() -> None:
    clock = _clock()
    clock.on_text(1000, "बीपी", is_final=False)
    assert clock.check(2799) is None
    assert clock.check(2800) == "silence"


def test_changed_partial_resets() -> None:
    clock = _clock()
    clock.on_text(1000, "a", is_final=False)
    clock.on_text(2000, "a b", is_final=False)
    assert clock.check(3799) is None
    assert clock.check(3800) == "silence"


def test_unchanged_partial_not_activity() -> None:
    clock = _clock()
    clock.on_text(1000, "a", is_final=False)
    clock.on_text(1500, "a", is_final=False)
    assert clock.check(2800) == "silence"


def test_empty_partial_after_final_not_activity() -> None:
    clock = _clock()
    clock.on_text(1000, "a", is_final=True)
    clock.on_text(1200, "", is_final=False)
    assert clock.check(2800) == "silence"


@pytest.mark.parametrize("mode,limit", [("report", 8000), ("confirm", 6000), ("correct", 6000)])
def test_no_speech(mode: str, limit: int) -> None:
    clock = _clock(mode)
    assert clock.has_text is False
    assert clock.check(limit - 1) is None
    assert clock.check(limit) == "no_speech"


def test_max_turn() -> None:
    clock = _clock()
    for ms in range(100, 60001, 100):
        clock.on_text(ms, f"w{ms}", is_final=False)
    assert clock.check(60000) == "max_turn"
    short = _clock(max_turn_s=5)
    for ms in range(100, 5001, 100):
        short.on_text(ms, f"w{ms}", is_final=False)
    assert short.check(5000) == "max_turn"


@pytest.mark.parametrize("mode,end", [("confirm", 900), ("correct", 1300)])
def test_mode_end_ms(mode: str, end: int) -> None:
    clock = _clock(mode)
    clock.on_text(500, "हाँ", is_final=True)
    assert clock.check(500 + end - 1) is None
    assert clock.check(500 + end) == "silence"


def test_max_turn_wins_over_silence() -> None:
    clock = _clock()
    clock.on_text(1000, "a", is_final=True)
    assert clock.check(60000) == "max_turn"


def test_unknown_mode_is_rejected() -> None:
    with pytest.raises(ValueError):
        TurnClock("shout")
