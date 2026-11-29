"""The speech socket sends the alternatives of a turn in ``turn_end`` as ``alts``.

A turn has a primary recogniser (the text, the words) and, while N-best is on, a secondary one (the
alternatives). Both are stand-ins (``tests/support/fake_vosk.py``): nothing here needs the Vosk model.
The same protocol against the real model is in ``tests/ws/test_nbest_vosk.py``."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

import app.voice.stt as stt_module
from app.config import load_settings
from app.main import create_app
from tests.support.fake_vosk import SECRET_TEXT, FakeRecognizer, fake_vosk_module

HELLO = {"t": "hello", "v": 1, "rate": 16000}
FRAME = bytes(3200)
HYPOTHESES = ["खून आ रहा है", "खून आ रहा", "खूब आ रहा है", "खून आना है", "जून आ रहा है"]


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


def one_turn(ws: WebSocketTestSession) -> list[dict[str, Any]]:
    ws.send_json(HELLO)
    assert ws.receive_json()["t"] == "ready"
    ws.send_json({"t": "turn", "mode": "report"})
    for _ in range(3):
        ws.send_bytes(FRAME)
    ws.send_json({"t": "end_turn"})
    events = []
    while not events or events[-1]["t"] != "turn_end":
        events.append(ws.receive_json())
    return events


def use(
    monkeypatch: pytest.MonkeyPatch, limit: int, *recognizers: FakeRecognizer | Exception
) -> None:
    monkeypatch.setattr(stt_module, "NBEST_ALTERNATIVES", limit)
    monkeypatch.setitem(sys.modules, "vosk", fake_vosk_module(list(recognizers)))


def heard(top: str) -> FakeRecognizer:
    return FakeRecognizer({2: [top]}, name="primary")


@pytest.mark.timeout(15)
def test_turn_end_carries_the_alts_of_the_turn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use(monkeypatch, 5, heard(HYPOTHESES[0]), FakeRecognizer({2: HYPOTHESES}))
    with TestClient(make_app(tmp_path)).websocket_connect("/ws/stt") as ws:
        events = one_turn(ws)
    assert [e["t"] for e in events] == ["final", "turn_end"]
    assert events[-1] == {
        "t": "turn_end",
        "text": HYPOTHESES[0],
        "reason": "client",
        "alts": HYPOTHESES[1:],
    }


@pytest.mark.timeout(15)
def test_the_final_event_keeps_its_word_confidences_while_alts_are_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use(monkeypatch, 5, heard(HYPOTHESES[0]), FakeRecognizer({2: HYPOTHESES}))
    with TestClient(make_app(tmp_path)).websocket_connect("/ws/stt") as ws:
        events = one_turn(ws)
    assert events[0] == {
        "t": "final",
        "text": HYPOTHESES[0],
        "words": [{"w": word, "c": 0.9} for word in HYPOTHESES[0].split()],
    }


@pytest.mark.timeout(15)
def test_turn_end_has_an_empty_alts_when_the_feature_is_off(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use(monkeypatch, 0, heard(HYPOTHESES[0]))
    with TestClient(make_app(tmp_path)).websocket_connect("/ws/stt") as ws:
        events = one_turn(ws)
    assert [e["t"] for e in events] == ["final", "turn_end"]
    assert events[-1] == {
        "t": "turn_end",
        "text": HYPOTHESES[0],
        "reason": "client",
        "alts": [],
    }


@pytest.mark.timeout(15)
def test_a_secondary_that_cannot_be_built_does_not_stop_the_socket(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use(monkeypatch, 5, heard(HYPOTHESES[0]), RuntimeError(SECRET_TEXT))
    with TestClient(make_app(tmp_path)).websocket_connect("/ws/stt") as ws:
        events = one_turn(ws)
    assert [e["t"] for e in events] == ["final", "turn_end"]
    assert events[-1]["alts"] == []
    assert events[-1]["text"] == HYPOTHESES[0]
