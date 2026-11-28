"""The request body cap against a real uvicorn server and a raw socket.

The unit tests drive the guard through the ASGI interface; these show what a client actually sees:
an answer, then the connection closed, for both HTTP implementations uvicorn can use.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from websockets.sync.client import connect

from app.config import load_settings
from app.main import create_app
from app.security import MAX_BODY_BYTES, BodyLimitMiddleware

START_TIMEOUT_S = 10.0
SOCKET_TIMEOUT_S = 10.0
CHUNK = 64 * 1024
HTTP_IMPLEMENTATIONS = ["h11", "httptools"]
TOO_LARGE = {"error": {"code": "body_too_large"}}
HEAD = (
    b"POST /api/extract HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\n"
    b"Connection: keep-alive\r\n"
)


@contextmanager
def _serving(app: Any, http: str = "auto", ws: str = "none") -> Iterator[int]:
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=0,
        http=http,
        ws=ws,
        log_config=None,
        access_log=False,
        lifespan="off",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="test-uvicorn")
    thread.start()
    try:
        deadline = time.monotonic() + START_TIMEOUT_S
        while not server.started:
            if time.monotonic() > deadline or not thread.is_alive():
                raise RuntimeError("the test server did not start")
            time.sleep(0.01)
        yield int(server.servers[0].sockets[0].getsockname()[1])
    finally:
        server.should_exit = True
        thread.join(timeout=START_TIMEOUT_S)


def _exchange(port: int, parts: list[bytes]) -> bytes:
    """Send `parts`, then read until the server closes the connection. A server that keeps the
    connection open fails the test by timeout."""
    received: list[bytes] = []
    with socket.create_connection(("127.0.0.1", port), timeout=SOCKET_TIMEOUT_S) as sock:
        try:
            for part in parts:
                sock.sendall(part)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the server answered and hung up before we finished: read what it said
        try:
            while data := sock.recv(65536):
                received.append(data)
        except ConnectionResetError:
            pass
    return b"".join(received)


def _chunked(sizes: list[int]) -> list[bytes]:
    parts = [HEAD + b"Transfer-Encoding: chunked\r\n\r\n"]
    for size in sizes:
        parts.append(f"{size:x}\r\n".encode() + b" " * size + b"\r\n")
    parts.append(b"0\r\n\r\n")
    return parts


def _body_of(answer: bytes) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(answer.split(b"\r\n\r\n", 1)[1])
    return body


@pytest.fixture
def app(tmp_path: Path) -> Any:
    return create_app(replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none"))


@pytest.mark.parametrize("http", HTTP_IMPLEMENTATIONS)
def test_a_declared_length_over_the_limit_gets_a_413_and_a_closed_connection(
    app: Any, http: str
) -> None:
    declared = f"Content-Length: {MAX_BODY_BYTES * 20}\r\n\r\n".encode()
    with _serving(app, http=http) as port:
        answer = _exchange(port, [HEAD + declared])
    assert answer.startswith(b"HTTP/1.1 413")
    assert b"connection: close" in answer.lower()
    assert _body_of(answer) == TOO_LARGE


@pytest.mark.parametrize("http", HTTP_IMPLEMENTATIONS)
def test_a_chunked_body_over_the_limit_gets_a_413_and_a_closed_connection(
    app: Any, http: str
) -> None:
    sizes = [CHUNK] * (MAX_BODY_BYTES // CHUNK) + [1]
    with _serving(app, http=http) as port:
        answer = _exchange(port, _chunked(sizes))
    assert answer.startswith(b"HTTP/1.1 413")
    assert _body_of(answer) == TOO_LARGE


@pytest.mark.parametrize("http", HTTP_IMPLEMENTATIONS)
def test_the_server_keeps_answering_after_a_refusal(app: Any, http: str) -> None:
    ok = json.dumps({"text": "बीपी एक सौ बीस बटा अस्सी है"}, ensure_ascii=False).encode()
    small = HEAD + b"Connection: close\r\n" + f"Content-Length: {len(ok)}\r\n\r\n".encode() + ok
    with _serving(app, http=http) as port:
        refused = _exchange(port, [HEAD + f"Content-Length: {MAX_BODY_BYTES * 2}\r\n\r\n".encode()])
        answered = _exchange(port, [small])
    assert refused.startswith(b"HTTP/1.1 413")
    assert answered.startswith(b"HTTP/1.1 200")


async def _talker(scope: dict[str, Any], receive: Any, send: Any) -> None:
    await receive()  # websocket.connect
    await send({"type": "websocket.accept"})
    for _ in range(3):
        heard = await receive()
        await send({"type": "websocket.send", "text": str(len(heard["text"]))})
    await send({"type": "websocket.close", "code": 1000})


def test_a_websocket_may_carry_more_than_the_limit_in_all() -> None:
    guarded = BodyLimitMiddleware(_talker, max_bytes=100)
    frame = "x" * 90  # three frames of 90 bytes are 270 bytes, over the 100 bytes of the cap
    with _serving(guarded, ws="websockets-sansio") as port:
        with connect(f"ws://127.0.0.1:{port}/ws/stt") as client:
            answers = []
            for _ in range(3):
                client.send(frame)
                answers.append(client.recv())
    assert answers == ["90", "90", "90"]
