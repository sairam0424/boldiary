"""A session slot comes back within seconds of the server closing the socket, with the real speech
model behind the socket (finding V-12). The Docker test stage and CI run this; it needs Vosk."""

import time

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from tests.helpers.wavstream import SyncSocketWire
from tests.ws.conftest import HELLO, RealServer, clip_pcm

RELEASE_BUDGET_S = 2.0
GIVE_UP_S = 25.0
POLL_S = 0.02
OVERSIZED = 70000  # over the server's 65536-byte frame limit
OVER_AUDIO_FRAME = 33000  # under that limit, over the 32000-byte audio frame limit
AUDIO_FRAME = 3200
AUDIO_FRAMES = 10


def _open(server: RealServer) -> SyncSocketWire:
    wire = SyncSocketWire(connect(server.url, open_timeout=10, close_timeout=2, legacy=True))
    wire.send_json(HELLO)
    assert wire.receive_json()["t"] == "ready"
    return wire


def _seconds_until_no_sessions(server: RealServer, since: float) -> float:
    while server.healthz()["active_sessions"] != 0:
        assert time.monotonic() - since < GIVE_UP_S, "the slot was never released"
        time.sleep(POLL_S)
    return time.monotonic() - since


def test_oversize_frame_frees_its_slot_promptly(real_server: RealServer) -> None:
    wire = _open(real_server)
    try:
        sent = time.monotonic()
        wire.send_bytes(bytes(OVERSIZED))
        with pytest.raises(ConnectionClosed) as closed:
            wire.connection.recv(timeout=10)
        assert closed.value.rcvd is not None and closed.value.rcvd.code == 1009
        assert _seconds_until_no_sessions(real_server, sent) < RELEASE_BUDGET_S
    finally:
        wire.connection.close()


def test_oversize_frame_inside_a_turn_frees_its_slot_promptly(real_server: RealServer) -> None:
    pcm = clip_pcm("danger_bp")
    wire = _open(real_server)
    try:
        wire.send_json({"t": "turn", "mode": "report"})
        for start in range(0, AUDIO_FRAMES * AUDIO_FRAME, AUDIO_FRAME):
            wire.send_bytes(pcm[start : start + AUDIO_FRAME])
        sent = time.monotonic()
        wire.send_bytes(bytes(OVERSIZED))
        assert _seconds_until_no_sessions(real_server, sent) < RELEASE_BUDGET_S
    finally:
        wire.connection.close()


def test_a_protocol_error_frees_its_slot_promptly(real_server: RealServer) -> None:
    wire = _open(real_server)
    try:
        sent = time.monotonic()
        wire.send_bytes(bytes(OVER_AUDIO_FRAME))
        event = wire.receive_json()
        assert (event["t"], event["code"], event["fatal"]) == ("error", "bad_frame", True)
        assert _seconds_until_no_sessions(real_server, sent) < RELEASE_BUDGET_S
    finally:
        wire.connection.close()
