import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.helpers.wavstream import stream_turn
from tests.ws.conftest import HELLO, active_sessions, clip_pcm

READY = {"t": "ready", "model": "vosk-model-small-hi-0.22", "max_turn_s": 60}


def _hello(ws) -> None:
    ws.send_json(HELLO)
    assert ws.receive_json() == READY


def test_ready_first(stt_client: TestClient) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        ws.send_json(HELLO)
        assert ws.receive_json() == READY


@pytest.mark.parametrize("bad", [{"rate": 44100}, {"v": 2}], ids=["rate", "version"])
def test_bad_hello(stt_client: TestClient, bad: dict[str, int]) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        ws.send_json({**HELLO, **bad})
        event = ws.receive_json()
        assert (event["t"], event["code"], event["fatal"]) == ("error", "bad_frame", True)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_no_hello_times_out_as_idle(stt_client: TestClient) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        event = ws.receive_json()
        assert (event["t"], event["code"]) == ("error", "idle")


def test_audio_before_turn_is_ignored(stt_client: TestClient) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        ws.send_bytes(bytes(3200))
        events = stream_turn(ws, clip_pcm("silence"), mode="confirm", pad_ms=0)
        assert [e["t"] for e in events] == ["turn_end"]


@pytest.mark.parametrize("n", [0, 3201, 32002])
def test_bad_frame(stt_client: TestClient, n: int) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        ws.send_bytes(bytes(n))
        event = ws.receive_json()
        assert (event["t"], event["code"]) == ("error", "bad_frame")
    assert stt_client.get("/healthz").status_code == 200


def test_turn_while_open_closes_previous(stt_client: TestClient) -> None:
    pcm = clip_pcm("danger_bp")
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        ws.send_json({"t": "turn", "mode": "report"})
        for start in range(0, 20 * 3200, 3200):
            ws.send_bytes(pcm[start : start + 3200])
        ws.send_json({"t": "turn", "mode": "report"})
        events = []
        while not events or events[-1]["t"] != "turn_end":
            events.append(ws.receive_json())
        assert events[-1]["reason"] == "client"


def test_end_turn_reason(stt_client: TestClient) -> None:
    pcm = clip_pcm("danger_bp")
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        events = stream_turn(ws, pcm[: len(pcm) * 8 // 10], pad_ms=0, end_turn=True)
        ends = [e for e in events if e["t"] == "turn_end"]
        assert len(ends) == 1
        assert ends[0]["reason"] == "client"


def test_idle_only_inside_a_turn(stt_client: TestClient) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        ws.send_json({"t": "turn", "mode": "report"})
        event = ws.receive_json()
        assert (event["t"], event["code"]) == ("error", "idle")
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        time.sleep(1.5)
        events = stream_turn(ws, clip_pcm("silence"), mode="confirm", pad_ms=0)
        assert events[-1]["t"] == "turn_end"


def test_busy_when_full(stt_client: TestClient) -> None:
    with (
        stt_client.websocket_connect("/ws/stt") as first,
        stt_client.websocket_connect("/ws/stt") as second,
    ):
        _hello(first)
        _hello(second)
        with stt_client.websocket_connect("/ws/stt") as third:
            event = third.receive_json()
            assert (event["t"], event["code"], event["fatal"]) == ("error", "busy", True)
            with pytest.raises(WebSocketDisconnect) as closed:
                third.receive_json()
            assert closed.value.code == 1013


def test_disconnect_releases(stt_client: TestClient) -> None:
    pcm = clip_pcm("danger_bp")
    with stt_client.websocket_connect("/ws/stt") as ws:
        _hello(ws)
        ws.send_json({"t": "turn", "mode": "report"})
        ws.send_bytes(pcm[:3200])
        assert active_sessions(stt_client) == 1
    deadline = time.monotonic() + 2
    while active_sessions(stt_client) != 0:
        assert time.monotonic() < deadline, "the session was not released"
        time.sleep(0.05)
