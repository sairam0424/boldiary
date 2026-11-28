"""Text to speech against the real Piper voice. Needs the voice model, so it runs in the Docker
test stage (or CI), not on the Mac."""

from __future__ import annotations

import io
import os
import signal
import sys
import time
import wave
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from app.config import load_settings
from app.domain.readback import FIXED_PHRASES
from app.main import create_app
from app.voice.tts import WARM_PHRASES, PiperSupervisor, TtsService, TtsUnavailable
from fastapi.testclient import TestClient

BP_TEXT = "बी पी एक सौ चालीस बटा नब्बे"
MIN_SECONDS = 0.5
MIN_BYTES = 20000
READY_TIMEOUT_S = 120
WARM_TIMEOUT_S = 60
FINAL_STATES = ("ready", "unavailable", "off")
CACHE_CONTROL_FIXED = "public, max-age=31536000, immutable"


def valid_wav(data: bytes) -> bool:
    with wave.open(io.BytesIO(data), "rb") as reader:
        seconds = reader.getnframes() / reader.getframerate()
    return seconds > MIN_SECONDS and len(data) > MIN_BYTES


@pytest.fixture
async def svc(tmp_path: Path) -> AsyncIterator[TtsService]:
    service = TtsService(replace(load_settings(), data_dir=tmp_path))
    await service.start()
    assert service.state == "ready", service.reason
    try:
        yield service
    finally:
        await service.stop()


def _wait(client: TestClient, done) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_S
    while not done(client):
        assert time.monotonic() < deadline, "the app never settled"
        time.sleep(0.2)


def _settled(client: TestClient) -> bool:
    tts_state = client.get("/api/status").json()["tts"]["state"]
    return tts_state in FINAL_STATES and client.get("/readyz").status_code == 200


@pytest.fixture(scope="module")
def tts_client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    settings = replace(load_settings(), data_dir=tmp_path_factory.mktemp("tts-data"))
    with TestClient(create_app(settings)) as client:
        _wait(client, _settled)
        assert client.get("/api/status").json()["tts"]["state"] == "ready"
        yield client


def cache_dir(client: TestClient) -> Path:
    return client.app.state.settings.data_dir / "tts-cache"


def cached_files(client: TestClient) -> list[Path]:
    folder = cache_dir(client)
    return sorted(folder.glob("*.wav")) if folder.exists() else []


def wait_for_warm(client: TestClient) -> None:
    deadline = time.monotonic() + WARM_TIMEOUT_S
    while len(cached_files(client)) < len(WARM_PHRASES):
        assert time.monotonic() < deadline, "the fixed phrases were never cached"
        time.sleep(0.2)


async def test_supervisor_synthesizes(svc: TtsService) -> None:
    result = await svc.speak(BP_TEXT, use_cache=False)
    assert valid_wav(result.wav)
    assert result.engine == "piper"


async def test_child_killed_restarts(svc: TtsService) -> None:
    old_pid = svc.pid
    assert old_pid is not None
    os.kill(old_pid, signal.SIGKILL)
    result = await svc.speak("जाँच हो गई", use_cache=False)
    assert valid_wav(result.wav)
    assert svc.pid != old_pid


async def test_missing_model_never_crashes(tmp_path: Path) -> None:
    settings = replace(load_settings(), data_dir=tmp_path / "data", model_dir=tmp_path)
    service = TtsService(settings)
    await service.start()
    try:
        assert service.state == "unavailable"
        assert service.reason == "voice_missing"
        with pytest.raises(TtsUnavailable):
            await service.speak("नमस्ते")
    finally:
        await service.stop()
    with TestClient(create_app(settings)) as client:
        assert client.get("/").status_code == 200
        response = client.post("/api/tts", json={"text": "नमस्ते"})
        assert response.status_code == 503
        assert response.json()["error"]["fallback"] == "browser"


async def test_dead_child_is_unavailable() -> None:
    settings = load_settings()
    supervisor = PiperSupervisor(
        settings.model_dir,
        settings.piper_voice,
        argv=[sys.executable, "-c", "raise SystemExit(1)"],
    )
    await supervisor.start()
    try:
        assert supervisor.state == "unavailable"
        assert supervisor.reason == "piper_did_not_start"
    finally:
        await supervisor.stop()


async def test_stop_leaves_no_child(tmp_path: Path) -> None:
    service = TtsService(replace(load_settings(), data_dir=tmp_path))
    await service.start()
    pid = service.pid
    assert pid is not None
    await service.stop()
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_tts_route_dynamic_read_back(tts_client: TestClient) -> None:
    wait_for_warm(tts_client)
    files_before = cached_files(tts_client)
    n0 = tts_client.app.state.tts.synth_calls
    first = tts_client.post("/api/tts", json={"text": "नमस्ते"})
    assert first.status_code == 200
    body = first.json()
    assert body["cached"] is False
    audio = tts_client.get(body["url"])
    assert audio.status_code == 200
    assert audio.headers["content-type"] == "audio/wav"
    assert audio.content[:4] == b"RIFF"
    assert audio.headers["cache-control"] == "no-store"
    assert not (cache_dir(tts_client) / f"{body['key']}.wav").exists()
    assert cached_files(tts_client) == files_before
    second = tts_client.post("/api/tts", json={"text": "नमस्ते"})
    assert second.json()["cached"] is True
    assert tts_client.app.state.tts.synth_calls == n0 + 1


def test_fixed_phrase_is_persisted(tts_client: TestClient) -> None:
    response = tts_client.post("/api/tts", json={"text": FIXED_PHRASES["save.done"]})
    assert response.status_code == 200
    body = response.json()
    audio = tts_client.get(body["url"])
    assert audio.headers["cache-control"] == CACHE_CONTROL_FIXED
    assert (cache_dir(tts_client) / f"{body['key']}.wav").exists()


def test_engine_off_returns_503(tmp_path: Path) -> None:
    settings = replace(load_settings(), data_dir=tmp_path, tts_engine="off")
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/tts", json={"text": "नमस्ते"})
        assert response.status_code == 503
        assert response.json()["error"]["fallback"] == "browser"
        assert client.get("/healthz").json()["tts"] == "off"


@pytest.mark.parametrize(
    "method,path,payload,status",
    [
        ("post", "/api/tts", {"text": ""}, 422),
        ("post", "/api/tts", {"text": "अ" * 601}, 422),
        ("get", "/tts/zz.wav", None, 404),
        ("get", "/tts/../../etc/passwd.wav", None, 404),
    ],
)
def test_route_validation(tts_client: TestClient, method, path, payload, status) -> None:
    response = tts_client.post(path, json=payload) if method == "post" else tts_client.get(path)
    assert response.status_code == status


def test_warm_fills_fixed_phrases(tts_client: TestClient) -> None:
    wait_for_warm(tts_client)
    assert len(cached_files(tts_client)) == len(WARM_PHRASES)


def test_selftest_tts_check(tts_client: TestClient) -> None:
    body = tts_client.get("/api/selftest").json()
    assert body["ok"] is True, body
    assert [c["id"] for c in body["checks"]] == ["store", "domain", "stt", "tts"]
    assert body["tts"]["wav_ok"] is True
    assert body["tts"]["bytes"] > MIN_BYTES
    assert body["tts"]["cached"] is False
