"""Piper gets bounded retries in the background, and the readiness state follows the real state, so
a slow first start or a burst of crashes is no longer permanent and invisible (findings V-04 and
SRV-10). The child is a stand-in process."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.voice.tts as tts_module
from app.config import load_settings
from app.main import create_app
from app.voice.tts import TtsService
from tests.support.tts_child import fake_argv, starts, stub_settings

GOOD = "नमस्ते जी"
SETTLE_TIMEOUT_S = 20.0
POLL_S = 0.05
QUIET_S = 0.6
SHORT_DELAYS = (0.05, 0.05, 0.05)
KILLS = 3


@pytest.fixture(autouse=True)
def _fast_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts_module, "PROBE_PAUSE_S", 0.05)


@pytest.fixture
def piper_log(tmp_path: Path) -> Path:
    return tmp_path / "piper.log"


async def wait_for(done: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + SETTLE_TIMEOUT_S
    while not done():
        assert time.monotonic() < deadline, f"never happened: {what}"
        await asyncio.sleep(POLL_S)


def service(
    tmp_path: Path, log: Path, *extra: str, delays: tuple[float, ...] = SHORT_DELAYS
) -> tuple[TtsService, list[tuple[str, str]]]:
    """A service on the fake child, and the list of every (state, reason) it publishes."""
    tts = TtsService(stub_settings(tmp_path), argv=fake_argv(log, *extra), retry_delays=delays)
    seen: list[tuple[str, str]] = []
    tts.subscribe(lambda: seen.append((tts.state, tts.reason)))
    return tts, seen


@pytest.fixture
async def stopper() -> AsyncIterator[list[TtsService]]:
    started: list[TtsService] = []
    yield started
    for tts in started:
        await tts.stop()


async def test_a_failed_start_is_retried_in_the_background(
    tmp_path: Path, piper_log: Path, stopper: list[TtsService]
) -> None:
    tts, seen = service(tmp_path, piper_log, "--fail-first", "2")
    stopper.append(tts)
    await tts.start()
    assert (tts.state, tts.reason) == ("unavailable", "piper_did_not_start")
    assert starts(piper_log) == 1  # start() did not wait for the retries
    await wait_for(lambda: tts.state == "ready", "piper came back")
    assert starts(piper_log) == 3
    assert ("unavailable", "piper_did_not_start") in seen
    assert seen[-1] == ("ready", "")
    assert (await tts.speak(GOOD, use_cache=False)).engine == "piper"


async def test_the_retries_are_bounded(
    tmp_path: Path, piper_log: Path, stopper: list[TtsService]
) -> None:
    tts, _ = service(tmp_path, piper_log, "--fail-first", "99")
    stopper.append(tts)
    await tts.start()
    await wait_for(lambda: starts(piper_log) == 1 + len(SHORT_DELAYS), "every retry was made")
    await asyncio.sleep(QUIET_S)
    assert starts(piper_log) == 1 + len(SHORT_DELAYS)
    assert (tts.state, tts.reason) == ("unavailable", "piper_did_not_start")


async def test_a_request_after_the_retries_gave_up_starts_a_new_round(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, piper_log: Path, stopper: list[TtsService]
) -> None:
    monkeypatch.setattr(tts_module, "RECOVERY_COOLDOWN_S", 0.0)
    monkeypatch.setattr(tts_module, "RESTART_WINDOW_S", 0.3)
    tts, _ = service(tmp_path, piper_log, "--fail-first", str(1 + len(SHORT_DELAYS)))
    stopper.append(tts)
    await tts.start()
    await wait_for(lambda: starts(piper_log) == 1 + len(SHORT_DELAYS), "the first round ended")
    await asyncio.sleep(QUIET_S)
    assert tts.state == "unavailable"
    with pytest.raises(tts_module.TtsUnavailable):
        await tts.speak(GOOD, use_cache=False)
    await wait_for(lambda: tts.state == "ready", "a request revived piper")
    assert (await tts.speak(GOOD, use_cache=False)).engine == "piper"


async def test_requests_do_not_start_rounds_faster_than_the_cool_down(
    tmp_path: Path, piper_log: Path, stopper: list[TtsService]
) -> None:
    tts, _ = service(tmp_path, piper_log, "--fail-first", "99")
    stopper.append(tts)
    await tts.start()
    await wait_for(lambda: starts(piper_log) == 1 + len(SHORT_DELAYS), "the first round ended")
    await asyncio.sleep(QUIET_S)
    for _ in range(5):
        with pytest.raises(tts_module.TtsUnavailable):
            await tts.speak(GOOD, use_cache=False)
    await asyncio.sleep(QUIET_S)
    assert starts(piper_log) == 1 + len(SHORT_DELAYS)


async def test_restart_limit_is_a_cool_down_not_the_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, piper_log: Path, stopper: list[TtsService]
) -> None:
    monkeypatch.setattr(tts_module, "RESTART_WINDOW_S", 3.0)
    tts, seen = service(tmp_path, piper_log, delays=(0.5,) * 12)
    stopper.append(tts)
    await tts.start()
    for _ in range(KILLS):
        pid = tts.pid
        assert pid is not None
        os.kill(pid, signal.SIGKILL)
        assert (await tts.speak(GOOD, use_cache=False)).engine == "piper"
    pid = tts.pid
    assert pid is not None
    os.kill(pid, signal.SIGKILL)
    with pytest.raises(tts_module.TtsUnavailable):
        await tts.speak(GOOD, use_cache=False)
    assert ("unavailable", "restart_limit") in seen
    await wait_for(lambda: tts.state == "ready", "the cool-down passed and piper came back")
    assert (await tts.speak(GOOD, use_cache=False)).engine == "piper"


async def test_stop_cancels_the_background_retry(tmp_path: Path, piper_log: Path) -> None:
    tts, _ = service(tmp_path, piper_log, "--fail-first", "99", delays=(0.3,) * 3)
    await tts.start()
    await tts.stop()
    await asyncio.sleep(QUIET_S + 0.3)
    assert starts(piper_log) == 1


def test_the_start_up_schedule_outlasts_the_restart_window() -> None:
    assert sum(tts_module.START_RETRY_DELAYS_S) >= tts_module.RESTART_WINDOW_S
    assert len(tts_module.START_RETRY_DELAYS_S) <= 6


def app_with_fake_piper(tmp_path: Path, piper_log: Path, *extra: str) -> TestClient:
    settings = stub_settings(tmp_path)
    app = create_app(settings)
    app.state.tts = TtsService(
        settings, argv=fake_argv(piper_log, *extra), retry_delays=SHORT_DELAYS
    )
    return TestClient(app)


def tts_status(client: TestClient) -> dict[str, str]:
    body: dict[str, dict[str, str]] = client.get("/api/status").json()
    return body["tts"]


def test_the_status_endpoints_follow_the_real_tts_state(tmp_path: Path, piper_log: Path) -> None:
    client = app_with_fake_piper(tmp_path, piper_log, "--fail-first", "2")
    seen: set[tuple[str, str]] = set()
    with client:
        deadline = time.monotonic() + SETTLE_TIMEOUT_S
        while (status := tts_status(client))["state"] != "ready":
            seen.add((status["state"], status["reason"]))
            assert time.monotonic() < deadline, "tts never became ready"
            time.sleep(POLL_S)
        assert ("unavailable", "piper_did_not_start") in seen
        assert tts_status(client) == {"state": "ready", "reason": ""}
        assert client.get("/healthz").json()["tts"] == "ready"
        assert client.get("/readyz").json()["components"]["tts"] == "ready"


def test_the_start_up_log_names_the_final_tts_state(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.main")
    settings = replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "no-models")
    with TestClient(create_app(settings)) as client:
        deadline = time.monotonic() + SETTLE_TIMEOUT_S
        while tts_status(client)["state"] == "loading":
            assert time.monotonic() < deadline, "tts never settled"
            time.sleep(POLL_S)
    messages = [r.getMessage() for r in caplog.records if r.name == "app.main"]
    assert any("voice_missing" in message for message in messages), messages
