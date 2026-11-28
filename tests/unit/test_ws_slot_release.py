"""A speech socket gives its slot back promptly when the server closes it, even for a client that
never reads (findings V-03 and V-12). The server is the real one, started with ``python -m app`` on
its own port and with no speech model, so the checks do not depend on Vosk."""

from __future__ import annotations

import base64
import http.client
import json
import os
import socket
import struct
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

REPO = Path(__file__).resolve().parents[2]
SERVER_TIMEOUT_S = 60
RELEASE_BUDGET_S = 2.0
GIVE_UP_S = 25.0
POLL_S = 0.02
OVERSIZED = 70000  # more than the server's 65536-byte frame limit
OPCODE_TEXT = 0x1
OPCODE_BINARY = 0x2
FIN = 0x80
MASKED = 0x80
SHORT_FRAME_MAX = 125
MEDIUM_FRAME_MAX = 65535
MEDIUM_LENGTH_MARK = 126
LONG_LENGTH_MARK = 127
MASK_BYTES = 4
UPGRADE_RESPONSE_LIMIT = 4096


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Server:
    def __init__(self, port: int) -> None:
        self.port = port

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/ws/stt"

    def active_sessions(self) -> int:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/healthz")
            return int(json.loads(conn.getresponse().read())["active_sessions"])
        finally:
            conn.close()

    def wait_for_sessions(self, count: int, limit_s: float = GIVE_UP_S) -> float:
        """Seconds until ``active_sessions`` equals ``count`` (``inf`` if it never does)."""
        started = time.monotonic()
        while self.active_sessions() != count:
            if time.monotonic() - started > limit_s:
                return float("inf")
            time.sleep(POLL_S)
        return time.monotonic() - started


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    port = _free_port()
    env = {
        **os.environ,
        "BOLDIARY_PORT": str(port),
        "BOLDIARY_DATA_DIR": str(tmp_path_factory.mktemp("slot-data")),
        "BOLDIARY_MODEL_DIR": str(tmp_path_factory.mktemp("no-models")),
        "BOLDIARY_MAX_SESSIONS": "4",
        "BOLDIARY_TTS_ENGINE": "off",
    }
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            found = Server(port)
            deadline = time.monotonic() + SERVER_TIMEOUT_S
            while True:
                assert process.poll() is None, "the server exited"
                assert time.monotonic() < deadline, "the server never answered"
                try:
                    found.active_sessions()
                    break
                except OSError:
                    time.sleep(0.1)
            yield found
        finally:
            process.terminate()
            process.wait(timeout=30)


def _masked_frame(opcode: int, payload: bytes) -> bytes:
    length = len(payload)
    if length <= SHORT_FRAME_MAX:
        header = bytes([FIN | opcode, MASKED | length])
    elif length <= MEDIUM_FRAME_MAX:
        header = bytes([FIN | opcode, MASKED | MEDIUM_LENGTH_MARK]) + struct.pack("!H", length)
    else:
        header = bytes([FIN | opcode, MASKED | LONG_LENGTH_MARK]) + struct.pack("!Q", length)
    mask = os.urandom(MASK_BYTES)
    body = bytes(byte ^ mask[index % MASK_BYTES] for index, byte in enumerate(payload))
    return header + mask + body


def _raw_socket(server: Server) -> socket.socket:
    """A WebSocket client by hand: it opens the socket and then never reads from it again."""
    sock = socket.create_connection(("127.0.0.1", server.port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    request = (
        f"GET /ws/stt HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nUpgrade: websocket\r\n"
        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(request.encode())
    answer = b""
    while b"\r\n\r\n" not in answer and len(answer) < UPGRADE_RESPONSE_LIMIT:
        answer += sock.recv(1024)
    assert answer.startswith(b"HTTP/1.1 101"), answer[:80]
    return sock


def test_an_oversized_frame_frees_the_slot_for_a_polite_client(server: Server) -> None:
    wire = connect(server.url, open_timeout=10, close_timeout=2, legacy=True)
    try:
        assert server.wait_for_sessions(1, limit_s=RELEASE_BUDGET_S) < RELEASE_BUDGET_S
        sent = time.monotonic()
        wire.send(bytes(OVERSIZED))
        with pytest.raises(ConnectionClosed) as closed:
            wire.recv(timeout=10)
        assert closed.value.rcvd is not None and closed.value.rcvd.code == 1009
        server.wait_for_sessions(0)
        assert time.monotonic() - sent < RELEASE_BUDGET_S
    finally:
        wire.close()


def test_an_oversized_frame_frees_the_slot_for_a_client_that_never_reads(server: Server) -> None:
    sock = _raw_socket(server)
    try:
        assert server.wait_for_sessions(1, limit_s=RELEASE_BUDGET_S) < RELEASE_BUDGET_S
        sent = time.monotonic()
        sock.sendall(_masked_frame(OPCODE_BINARY, bytes(OVERSIZED)))
        server.wait_for_sessions(0)
        assert time.monotonic() - sent < RELEASE_BUDGET_S
    finally:
        sock.close()


def test_a_fatal_error_frees_the_slot_for_a_client_that_never_reads(server: Server) -> None:
    sock = _raw_socket(server)
    try:
        assert server.wait_for_sessions(1, limit_s=RELEASE_BUDGET_S) < RELEASE_BUDGET_S
        sent = time.monotonic()
        sock.sendall(_masked_frame(OPCODE_TEXT, b"this is not json"))  # a fatal error either way
        server.wait_for_sessions(0)
        assert time.monotonic() - sent < RELEASE_BUDGET_S
    finally:
        sock.close()
