"""A speech session is bounded in wall-clock time between turns, and a failure inside the socket
handler ends as a protocol error, not a dropped connection (findings SRV-06, V-02 and V-05).

The recogniser is a stand-in object: a session that only says hello never touches it. Nothing here
needs the Vosk model."""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

import app.voice.stt as stt_module
import app.voice.ws as ws_module
from app.config import load_settings
from app.main import create_app

HELLO = {"t": "hello", "v": 1, "rate": 16000}
SHORT_LIMIT_S = 0.4
IDLE_S = 30.0
SHORT_IDLE_S = 0.2
PAUSE_S = 0.8
RELEASE_WAIT_S = 2.0
NESTING = 60000  # under the 65536-byte frame limit, far over the JSON parser's depth limit


def make_app(tmp_path: Path, *, idle_s: float = IDLE_S) -> FastAPI:
    settings = replace(
        load_settings({}),
        data_dir=tmp_path,
        model_dir=tmp_path / "no-models",
        max_sessions=2,
        idle_s=idle_s,
        tts_engine="off",
    )
    application = create_app(settings)
    application.state.stt.model = object()
    return application


def wait_for_no_sessions(application: FastAPI) -> None:
    deadline = time.monotonic() + RELEASE_WAIT_S
    while application.state.sessions.count != 0:
        assert time.monotonic() < deadline, "the session was not released"
        time.sleep(0.02)


def hello(ws: WebSocketTestSession) -> None:
    ws.send_json(HELLO)
    assert ws.receive_json()["t"] == "ready"


@pytest.mark.timeout(15)
def test_a_hello_with_no_turn_is_closed_after_the_between_turn_limit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ws_module, "BETWEEN_TURN_IDLE_S", SHORT_LIMIT_S)
    application = make_app(tmp_path)
    started = time.monotonic()
    with TestClient(application).websocket_connect("/ws/stt") as ws:
        hello(ws)
        event = ws.receive_json()
        assert (event["t"], event["code"], event["fatal"]) == ("error", "idle", True)
        assert "idle" in event["msg"]
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1000
    assert SHORT_LIMIT_S <= time.monotonic() - started < RELEASE_WAIT_S * 2
    wait_for_no_sessions(application)


def test_the_between_turn_limit_is_generous() -> None:
    assert 120 <= ws_module.BETWEEN_TURN_IDLE_S <= 600


def test_a_pause_longer_than_the_turn_idle_time_is_fine_between_turns(tmp_path: Path) -> None:
    application = make_app(tmp_path, idle_s=SHORT_IDLE_S)
    with TestClient(application).websocket_connect("/ws/stt") as ws:
        hello(ws)
        time.sleep(PAUSE_S)
        assert application.state.sessions.count == 1
        ws.send_json({"t": "end_turn"})
        time.sleep(SHORT_IDLE_S)
        assert application.state.sessions.count == 1
    wait_for_no_sessions(application)


def test_nested_json_gets_a_protocol_error_and_frees_the_slot(tmp_path: Path) -> None:
    application = make_app(tmp_path)
    with TestClient(application).websocket_connect("/ws/stt") as ws:
        hello(ws)
        ws.send_text("[" * NESTING)
        event = ws.receive_json()
        assert (event["t"], event["code"], event["fatal"]) == ("error", "bad_frame", True)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    wait_for_no_sessions(application)


def test_an_unexpected_failure_is_reported_logged_by_class_and_frees_the_slot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(model: object) -> None:
        raise RuntimeError("SECRET-WORDS the nurse said")

    monkeypatch.setattr(stt_module, "_new_recognizer", explode)
    application = make_app(tmp_path)
    with TestClient(application).websocket_connect("/ws/stt") as ws:
        hello(ws)
        ws.send_json({"t": "turn", "mode": "report"})
        assert ws.receive_json() == {
            "t": "error",
            "code": "stt_unavailable",
            "msg": ws_module.INTERNAL_ERROR_MSG,
            "fatal": True,
        }
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1011
    wait_for_no_sessions(application)
    logged = "\n".join(r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING)
    assert "RuntimeError" in logged
    assert "SECRET-WORDS" not in caplog.text
