"""When Piper cannot start, the log says why: the failure and the last lines the child printed
(finding V-06). The child is a stand-in process; nothing a user said is ever logged."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

import app.voice.tts as tts_module
from app.voice.tts import PiperSupervisor
from tests.support.tts_child import STDERR_FATAL, fake_argv, stub_settings

CHATTER_LINES = 2000
PIPE_BUFFER_BYTES = 65536


@pytest.fixture(autouse=True)
def _fast_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts_module, "PROBE_PAUSE_S", 0.05)


def supervisor(tmp_path: Path, *extra: str) -> PiperSupervisor:
    settings = stub_settings(tmp_path)
    return PiperSupervisor(
        settings.model_dir, settings.piper_voice, argv=fake_argv(tmp_path / "piper.log", *extra)
    )


def warnings(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING)


async def test_failed_start_logs_the_exit_and_the_last_stderr_lines(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    child = supervisor(tmp_path, "--fail-first", "99")
    await child.start()
    try:
        assert (child.state, child.reason) == ("unavailable", "piper_did_not_start")
    finally:
        await child.stop()
    logged = warnings(caplog)
    assert "piper did not start" in logged
    assert STDERR_FATAL in logged


async def test_missing_voice_file_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    settings = stub_settings(tmp_path)
    child = PiperSupervisor(tmp_path / "nowhere", settings.piper_voice)
    await child.start()
    assert child.reason == "voice_missing"
    assert settings.piper_voice in warnings(caplog)


async def test_stderr_is_drained_and_only_a_tail_is_kept(tmp_path: Path) -> None:
    assert CHATTER_LINES * tts_module.STDERR_LINE_CHARS > PIPE_BUFFER_BYTES
    child = supervisor(tmp_path, "--chatter", str(CHATTER_LINES))
    await child.start()
    try:
        assert child.state == "ready", child.reason  # a full, unread pipe would block the child
        tail = child.stderr_tail
        assert 0 < len(tail) <= tts_module.STDERR_TAIL_LINES
        assert tail[-1] == "fake piper listening"
        assert all(len(line) <= tts_module.STDERR_LINE_CHARS for line in tail)
    finally:
        await child.stop()
