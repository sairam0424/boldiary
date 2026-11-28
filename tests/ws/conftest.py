"""Shared pieces for the speech tests. They need the Vosk model, so they run in the Docker test
stage (or CI), not on the Mac."""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.healthcheck import main as healthcheck
from app.main import create_app
from app.voice.fixtures import load_manifest
from app.voice.pcm import wav_to_pcm16k

HELLO = {"t": "hello", "v": 1, "rate": 16000}
READY_TIMEOUT_S = 90
RELEASE_TIMEOUT_S = 5
REPO = Path(__file__).resolve().parents[2]


def clip_pcm(clip_id: str) -> bytes:
    fixtures_dir = load_settings().fixtures_dir
    clip = next(c for c in load_manifest(fixtures_dir) if c.id == clip_id)
    return wav_to_pcm16k((fixtures_dir / "audio" / clip.file).read_bytes())


def active_sessions(client: TestClient) -> int:
    return int(client.get("/healthz").json()["active_sessions"])


def wait_until_no_sessions(client: TestClient) -> None:
    deadline = time.monotonic() + RELEASE_TIMEOUT_S
    while active_sessions(client) != 0:
        assert time.monotonic() < deadline, "sessions were not released"
        time.sleep(0.05)


@pytest.fixture(scope="module")
def stt_client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    settings = replace(
        load_settings(),
        data_dir=tmp_path_factory.mktemp("data"),
        max_sessions=2,
        idle_s=1.0,
    )
    with TestClient(create_app(settings)) as client:
        deadline = time.monotonic() + READY_TIMEOUT_S
        while client.get("/readyz").status_code != 200:
            assert time.monotonic() < deadline, "the speech model never became ready"
            time.sleep(0.2)
        yield client


@pytest.fixture(autouse=True)
def _sessions_released(request: pytest.FixtureRequest) -> Iterator[None]:
    """Each test starts with every earlier socket fully released."""
    yield
    if "stt_client" in request.fixturenames:
        wait_until_no_sessions(request.getfixturevalue("stt_client"))


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class RealServer:
    def __init__(self, port: int, data_dir: Path) -> None:
        self.port = port
        self.data_dir = data_dir

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/ws/stt"

    def healthz(self) -> dict[str, object]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/healthz")
            body: dict[str, object] = json.loads(conn.getresponse().read())
            return body
        finally:
            conn.close()

    def wait_until_no_sessions(self) -> None:
        deadline = time.monotonic() + RELEASE_TIMEOUT_S
        while self.healthz()["active_sessions"] != 0:
            assert time.monotonic() < deadline, "sessions were not released"
            time.sleep(0.05)


@pytest.fixture(scope="module")
def real_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RealServer]:
    port = _free_port()
    data_dir = tmp_path_factory.mktemp("real-data")
    env = {
        **os.environ,
        "BOLDIARY_PORT": str(port),
        "BOLDIARY_DATA_DIR": str(data_dir),
        "BOLDIARY_MAX_SESSIONS": "4",
        "BOLDIARY_TTS_ENGINE": "off",
    }
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            deadline = time.monotonic() + READY_TIMEOUT_S
            while healthcheck(["--ready", "--port", str(port)]) != 0:
                assert server.poll() is None, "the server exited"
                assert time.monotonic() < deadline, "the server never became ready"
                time.sleep(0.2)
            yield RealServer(port, data_dir)
        finally:
            server.terminate()
            server.wait(timeout=30)
