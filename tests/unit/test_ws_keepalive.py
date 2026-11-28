"""A message that changes nothing does not keep a speech session alive (finding V-02, the
between-turn limit).

The between-turn clock starts when the session becomes idle between turns. A no-op ``end_turn`` or a
stray audio frame sent while no turn is open must not restart it, or one client holds a slot for
ever by sending one every few minutes. Starting a turn and ending it is real work and does restart
the clock. The recogniser is a stand-in object: nothing here needs the Vosk model."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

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
LIMIT_S = 0.8
KEEPALIVE_GAP_S = 0.1
KEEPALIVE_FOR_S = 2.4
RELEASE_WAIT_S = 2.0
HALF_LIMIT_S = LIMIT_S / 2
FRAME = bytes(640)  # 20 ms of silence: a valid frame


class StandInRecognizer:
    """The one call that ends a turn, with nothing recognised."""

    def FinalResult(self) -> str:
        return json.dumps({"text": ""})


def make_app(tmp_path: Path) -> FastAPI:
    settings = replace(
        load_settings({}),
        data_dir=tmp_path,
        model_dir=tmp_path / "no-models",
        max_sessions=2,
        idle_s=30.0,
        tts_engine="off",
    )
    application = create_app(settings)
    application.state.stt.model = object()
    return application


def hello(ws: WebSocketTestSession) -> None:
    ws.send_json(HELLO)
    assert ws.receive_json()["t"] == "ready"


def keep_sending(ws: WebSocketTestSession, send: Any, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        send(ws)
        time.sleep(KEEPALIVE_GAP_S)


def send_end_turn(ws: WebSocketTestSession) -> None:
    ws.send_json({"t": "end_turn"})


def send_stray_audio(ws: WebSocketTestSession) -> None:
    ws.send_bytes(FRAME)


@pytest.mark.timeout(15)
@pytest.mark.parametrize("send", [send_end_turn, send_stray_audio], ids=["end_turn", "audio"])
def test_a_stream_of_no_ops_between_turns_does_not_hold_the_slot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, send: Any
) -> None:
    monkeypatch.setattr(ws_module, "BETWEEN_TURN_IDLE_S", LIMIT_S)
    application = make_app(tmp_path)
    with TestClient(application).websocket_connect("/ws/stt") as ws:
        hello(ws)
        keep_sending(ws, send, KEEPALIVE_FOR_S)
        assert application.state.sessions.count == 0
        event = ws.receive_json()
        assert (event["t"], event["code"], event["fatal"]) == ("error", "idle", True)
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1000


@pytest.mark.timeout(15)
def test_a_real_turn_restarts_the_between_turn_clock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ws_module, "BETWEEN_TURN_IDLE_S", LIMIT_S)
    monkeypatch.setattr(stt_module, "_new_recognizer", lambda model: StandInRecognizer())
    application = make_app(tmp_path)
    with TestClient(application).websocket_connect("/ws/stt") as ws:
        hello(ws)
        time.sleep(HALF_LIMIT_S)
        ws.send_json({"t": "turn", "mode": "report"})
        ws.send_json({"t": "end_turn"})
        assert ws.receive_json()["t"] == "turn_end"
        time.sleep(HALF_LIMIT_S)  # LIMIT_S has passed since hello, but not since the turn ended
        assert application.state.sessions.count == 1
        ws.send_json({"t": "end_turn"})
        deadline = time.monotonic() + RELEASE_WAIT_S
        while application.state.sessions.count != 0:
            assert time.monotonic() < deadline, "the session was not released"
            time.sleep(0.02)
