"""A text Piper cannot say is a per-input failure, never a crash: it must not cost a restart, and no
single text may hold the synthesis lock for long (finding V-01). The child is a stand-in process."""

from __future__ import annotations

import logging
import os
import signal
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

import app.voice.tts as tts_module
from app.voice.pronounce import to_spoken
from app.voice.tts import TtsService, TtsUnavailable
from tests.support.tts_child import make_service, posts, starts

GOOD = "नमस्ते जी"
FULL_READ_BACK = "बी पी एक सौ चालीस बटा नब्बे " * 14
UNSPEAKABLE = ["?", "...", "!", "-", ",", "()", "[]", "?!", "\u2014", "\u200d", "\x00", "।", " ? "]
REJECTED_REQUESTS = 5
SLOW_TEXT = "SLOW"
SHORT_TIMEOUT_S = 0.5


@pytest.fixture(autouse=True)
def _fast_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts_module, "PROBE_PAUSE_S", 0.05)


@pytest.fixture
def piper_log(tmp_path: Path) -> Path:
    return tmp_path / "piper.log"


@pytest.fixture
async def svc(tmp_path: Path, piper_log: Path) -> AsyncIterator[TtsService]:
    service = make_service(tmp_path, piper_log)
    await service.start()
    assert service.state == "ready", service.reason
    try:
        yield service
    finally:
        await service.stop()


async def test_a_text_the_live_child_rejects_costs_no_restart(
    svc: TtsService, piper_log: Path
) -> None:
    pid = svc.pid
    for _ in range(REJECTED_REQUESTS):
        with pytest.raises(TtsUnavailable):
            await svc.speak("REJECT मरीज़", use_cache=False)
        assert svc.state == "ready", svc.reason
    assert svc.pid == pid
    assert starts(piper_log) == 1
    assert (await svc.speak(GOOD, use_cache=False)).engine == "piper"


async def test_the_rejection_has_its_own_error_type(svc: TtsService) -> None:
    from app.voice.tts import PiperRejected

    assert issubclass(PiperRejected, TtsUnavailable)
    with pytest.raises(PiperRejected):
        await svc.speak("REJECT मरीज़", use_cache=False)


@pytest.mark.parametrize("text", UNSPEAKABLE)
async def test_text_with_nothing_to_say_never_reaches_piper(
    svc: TtsService, piper_log: Path, text: str
) -> None:
    before = posts(piper_log)
    with pytest.raises(TtsUnavailable, match="nothing_to_say"):
        await svc.speak(text, use_cache=False)
    assert posts(piper_log) == before
    assert svc.state == "ready"


async def test_many_unspeakable_requests_keep_speech_on(svc: TtsService, piper_log: Path) -> None:
    pid = svc.pid
    for text in UNSPEAKABLE * 2:
        with pytest.raises(TtsUnavailable):
            await svc.speak(text, use_cache=False)
    assert (svc.state, svc.pid, starts(piper_log)) == ("ready", pid, 1)
    assert (await svc.speak(GOOD, use_cache=False)).engine == "piper"


async def test_a_long_digit_text_is_refused_before_it_reaches_piper(
    svc: TtsService, piper_log: Path
) -> None:
    text = "7" * 600
    assert len(to_spoken(text)) > tts_module.MAX_SPOKEN_CHARS
    before = posts(piper_log)
    started = time.monotonic()
    with pytest.raises(TtsUnavailable, match="too_long"):
        await svc.speak(text, use_cache=False)
    assert time.monotonic() - started < 1.0
    assert posts(piper_log) == before
    assert svc.state == "ready"


async def test_a_full_read_back_is_still_spoken(svc: TtsService) -> None:
    assert len(to_spoken(FULL_READ_BACK)) < tts_module.MAX_SPOKEN_CHARS
    assert (await svc.speak(FULL_READ_BACK, use_cache=False)).engine == "piper"


def test_the_synthesis_timeout_scales_with_the_text() -> None:
    short, long = tts_module.synth_timeout("a" * 10), tts_module.synth_timeout("a" * 400)
    assert tts_module.MIN_SYNTH_TIMEOUT_S <= short < long <= tts_module.SYNTH_TIMEOUT_S
    assert tts_module.synth_timeout("a" * 100_000) == tts_module.SYNTH_TIMEOUT_S


async def test_a_slow_text_is_tried_once_then_the_child_is_replaced(
    monkeypatch: pytest.MonkeyPatch, svc: TtsService, piper_log: Path
) -> None:
    monkeypatch.setattr(tts_module, "MIN_SYNTH_TIMEOUT_S", SHORT_TIMEOUT_S)
    monkeypatch.setattr(tts_module, "SYNTH_TIMEOUT_S", SHORT_TIMEOUT_S)
    old_pid = svc.pid
    started = time.monotonic()
    with pytest.raises(TtsUnavailable):
        await svc.speak(SLOW_TEXT, use_cache=False)
    assert time.monotonic() - started < SHORT_TIMEOUT_S + 5
    assert posts(piper_log, len(SLOW_TEXT)) == 1  # no second try of a text that was too slow
    assert (svc.state, starts(piper_log)) == ("ready", 2)
    assert svc.pid != old_pid
    assert (await svc.speak(GOOD, use_cache=False)).engine == "piper"


async def test_a_killed_child_is_restarted_and_the_text_retried(
    svc: TtsService, piper_log: Path
) -> None:
    old_pid = svc.pid
    assert old_pid is not None
    os.kill(old_pid, signal.SIGKILL)
    assert (await svc.speak(GOOD, use_cache=False)).engine == "piper"
    assert svc.pid != old_pid
    assert starts(piper_log) == 2


async def test_user_text_never_reaches_the_log(
    svc: TtsService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(TtsUnavailable):
        await svc.speak("CRASH SECRET-NAME", use_cache=False)
    assert "SECRET-NAME" not in caplog.text
