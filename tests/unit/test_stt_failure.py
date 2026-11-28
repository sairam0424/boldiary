import os
import socket
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings, load_settings
from app.healthcheck import main as healthcheck
from app.main import create_app
from app.voice.stt import VoskProvider

REPO = Path(__file__).resolve().parents[2]
SETTLE_TIMEOUT_S = 60
HELLO = {"t": "hello", "v": 1, "rate": 16000}
CRASH = "import os,signal;os.kill(os.getpid(),signal.SIGSEGV)"


def s(tmp_path: Path) -> Settings:
    return replace(load_settings({}), model_dir=tmp_path / "none", data_dir=tmp_path)


def _with_model_dir(tmp_path: Path) -> Settings:
    settings = s(tmp_path)
    (settings.model_dir / "vosk" / settings.vosk_model).mkdir(parents=True)
    return settings


async def test_missing_model_marks_unavailable(tmp_path: Path) -> None:
    provider = VoskProvider(s(tmp_path))
    await provider.load()
    assert (provider.state, provider.reason, provider.model) == (
        "unavailable",
        "model_missing",
        None,
    )


async def test_canary_crash_is_contained(tmp_path: Path) -> None:
    provider = VoskProvider(_with_model_dir(tmp_path), canary_argv=[sys.executable, "-c", CRASH])
    await provider.load()
    assert provider.state == "unavailable"
    assert provider.reason == "vosk_crashed_-11"
    assert provider.model is None


async def test_canary_exit_3_means_not_installed(tmp_path: Path) -> None:
    provider = VoskProvider(
        _with_model_dir(tmp_path), canary_argv=[sys.executable, "-c", "raise SystemExit(3)"]
    )
    await provider.load()
    assert provider.reason == "vosk_not_installed"
    assert provider.model is None


def _wait_for_status(client: TestClient) -> None:
    deadline = time.monotonic() + SETTLE_TIMEOUT_S
    while client.get("/api/status").json()["stt"]["state"] == "loading":
        assert time.monotonic() < deadline, "stt never left loading"
        time.sleep(0.05)


def test_app_keeps_serving_when_stt_unavailable(tmp_path: Path) -> None:
    with TestClient(create_app(s(tmp_path))) as client:
        _wait_for_status(client)
        page = client.get("/")
        assert page.status_code == 200
        assert 'data-boldiary="main"' in page.text
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["stt"] == "unavailable"
        assert client.get("/readyz").status_code == 503
        with client.websocket_connect("/ws/stt") as ws:
            ws.send_json(HELLO)
            assert ws.receive_json() == {
                "t": "error",
                "code": "stt_unavailable",
                "msg": "model_missing",
                "fatal": True,
            }
            with pytest.raises(WebSocketDisconnect) as closed:
                ws.receive_json()
            assert closed.value.code == 1011


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@pytest.mark.timeout(150)
def test_healthcheck_cli_settles_when_stt_unavailable(tmp_path: Path) -> None:
    port = _free_port()
    env = {
        **os.environ,
        "BOLDIARY_PORT": str(port),
        "BOLDIARY_DATA_DIR": str(tmp_path / "data"),
        "BOLDIARY_MODEL_DIR": str(tmp_path / "models"),
        "BOLDIARY_TTS_ENGINE": "off",
    }
    (tmp_path / "data").mkdir()
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            deadline = time.monotonic() + 100
            while healthcheck(["--port", str(port)]) != 0:
                assert server.poll() is None, "the server exited"
                assert time.monotonic() < deadline, "the health check never settled"
                time.sleep(0.2)
            assert healthcheck(["--ready", "--port", str(port)]) == 1
        finally:
            server.terminate()
            server.wait(timeout=30)
