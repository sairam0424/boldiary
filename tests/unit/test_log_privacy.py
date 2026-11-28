"""No transcript or name reaches a log, whatever BOLDIARY_LOG_LEVEL is.

At DEBUG the WebSocket library writes every frame it sends and receives to the `uvicorn.error`
logger, and a frame carries the transcript. The server runs the real uvicorn and a real client here,
so the frames are the library's own.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
import uvicorn
from websockets.sync.client import connect

import app.__main__ as entry
from app.__main__ import configure_logging

# uvicorn's `websockets` implementation (the one the app serves with) is marked deprecated, and it
# uses a module and a handler signature the library marks deprecated. These three warnings are about
# that and nothing else; every other warning in these tests is still an error.
pytestmark = [
    pytest.mark.filterwarnings("ignore:websockets.legacy is deprecated:DeprecationWarning"),
    pytest.mark.filterwarnings("ignore:remove second argument of ws_handler:DeprecationWarning"),
    pytest.mark.filterwarnings(
        "ignore:The `websockets` implementation is deprecated:uvicorn.config.UvicornDeprecationWarning"
    ),
]

FRAME_LOGGERS = ("uvicorn.error", "websockets")
IMPLEMENTATIONS = ["websockets", "websockets-sansio"]
SPOKEN = "कमला देवी का बीपी एक सौ बीस बटा अस्सी है"
NAME = "कमला"
START_TIMEOUT_S = 10.0


@pytest.fixture(autouse=True)
def restore_logger_levels() -> Iterator[None]:
    saved = {name: logging.getLogger(name).level for name in FRAME_LOGGERS}
    yield
    for name, level in saved.items():
        logging.getLogger(name).setLevel(level)


async def _talker(scope: dict[str, Any], receive: Any, send: Any) -> None:
    """A WebSocket app that answers every text frame with a frame carrying the same words."""
    await receive()  # websocket.connect
    await send({"type": "websocket.accept"})
    heard = await receive()
    reply = json.dumps({"t": "final", "text": heard["text"], "words": []}, ensure_ascii=False)
    await send({"type": "websocket.send", "text": reply})
    await send({"type": "websocket.close", "code": 1000})


@contextmanager
def _serving(ws: str) -> Iterator[int]:
    config = uvicorn.Config(
        _talker,
        host="127.0.0.1",
        port=0,
        ws=ws,
        ws_per_message_deflate=False,
        ws_max_size=65536,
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


def _speak_over_a_websocket(ws: str) -> str:
    with _serving(ws) as port, connect(f"ws://127.0.0.1:{port}/ws/stt") as client:
        client.send(json.dumps({"t": "partial", "text": SPOKEN}, ensure_ascii=False))
        answer = client.recv()
    assert isinstance(answer, str)
    return answer


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(f"{r.name} {r.getMessage()}" for r in caplog.records)


@pytest.mark.parametrize("ws", IMPLEMENTATIONS)
def test_the_test_can_see_a_leak_when_the_levels_are_left_alone(
    caplog: pytest.LogCaptureFixture, ws: str
) -> None:
    caplog.set_level(logging.DEBUG)
    assert NAME in _speak_over_a_websocket(ws)  # the server did carry the words
    assert NAME in _logged(caplog)  # and, unconfigured, DEBUG puts them in the log


@pytest.mark.parametrize("ws", IMPLEMENTATIONS)
def test_at_debug_no_frame_text_reaches_any_log(caplog: pytest.LogCaptureFixture, ws: str) -> None:
    caplog.set_level(logging.DEBUG)
    configure_logging("DEBUG")
    assert NAME in _speak_over_a_websocket(ws)
    text = _logged(caplog)
    assert NAME not in text
    assert "देवी" not in text
    assert "बीपी" not in text


@pytest.mark.parametrize("level", ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
def test_at_every_level_no_frame_text_reaches_any_log(
    caplog: pytest.LogCaptureFixture, level: str
) -> None:
    caplog.set_level(logging.DEBUG)  # the capture takes everything the loggers let through
    configure_logging(level)
    _speak_over_a_websocket("websockets")
    assert NAME not in _logged(caplog)


@pytest.mark.parametrize(
    ("name", "floor"),
    [
        ("DEBUG", logging.INFO),
        ("INFO", logging.INFO),
        ("WARNING", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("CRITICAL", logging.CRITICAL),
    ],
)
def test_the_frame_loggers_are_never_below_info(name: str, floor: int) -> None:
    configure_logging(name)
    for logger in FRAME_LOGGERS:
        assert logging.getLogger(logger).getEffectiveLevel() == floor


def test_the_entry_point_applies_it_before_serving(monkeypatch: pytest.MonkeyPatch) -> None:
    served: list[dict[str, Any]] = []
    monkeypatch.setenv("BOLDIARY_LOG_LEVEL", "DEBUG")
    monkeypatch.setattr(entry.uvicorn, "run", lambda *args, **kwargs: served.append(kwargs))
    assert entry.main() == 0
    assert served  # it did reach the server start
    for logger in FRAME_LOGGERS:
        assert logging.getLogger(logger).getEffectiveLevel() == logging.INFO
