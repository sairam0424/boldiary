import threading

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from tests.helpers.wavstream import SyncSocketWire, stream_turn
from tests.ws.conftest import HELLO, RealServer, clip_pcm

SERVERS_SESSIONS = 4
REPEATS = 3
ALLOWED_FILES = {"boldiary.db", "boldiary.db-wal", "boldiary.db-shm"}


def _open(server: RealServer) -> SyncSocketWire:
    wire = SyncSocketWire(connect(server.url, open_timeout=10, close_timeout=2, legacy=True))
    wire.send_json(HELLO)
    assert wire.receive_json()["t"] == "ready"
    return wire


def _text(wire: SyncSocketWire, clip_id: str) -> str:
    events = stream_turn(wire, clip_pcm(clip_id))
    assert events[-1]["t"] == "turn_end", events[-1]
    return str(events[-1]["text"])


def _stream_all(wires: list[SyncSocketWire]) -> list[str]:
    results = [""] * len(wires)

    def run(wire: SyncSocketWire, index: int) -> None:
        results[index] = _text(wire, "danger_bp")

    threads = [threading.Thread(target=run, args=(w, i)) for i, w in enumerate(wires)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def _assert_fifth_socket_is_refused(server: RealServer) -> None:
    fifth = connect(server.url, open_timeout=10, close_timeout=2, legacy=True)
    try:
        event = SyncSocketWire(fifth).receive_json()
        assert (event["t"], event["code"]) == ("error", "busy")
        with pytest.raises(ConnectionClosed) as closed:
            fifth.recv(timeout=5)
        assert closed.value.rcvd is not None and closed.value.rcvd.code == 1013
    finally:
        fifth.close()


@pytest.mark.timeout(240)
def test_four_parallel_streams_equal_single(real_server: RealServer) -> None:
    single_wire = _open(real_server)
    try:
        single = _text(single_wire, "danger_bp")
    finally:
        single_wire.connection.close()
    assert single
    real_server.wait_until_no_sessions()
    for _ in range(REPEATS):
        wires = [_open(real_server) for _ in range(SERVERS_SESSIONS)]
        try:
            assert _stream_all(wires) == [single] * SERVERS_SESSIONS
            _assert_fifth_socket_is_refused(real_server)
        finally:
            for held in wires:
                held.connection.close()
        real_server.wait_until_no_sessions()


def test_abrupt_tcp_close_releases_session(real_server: RealServer) -> None:
    pcm = clip_pcm("danger_bp")
    wire = _open(real_server)
    wire.send_json({"t": "turn", "mode": "report"})
    for start in range(0, 10 * 3200, 3200):
        wire.send_bytes(pcm[start : start + 3200])
    wire.connection.socket.close()
    real_server.wait_until_no_sessions()
    fresh = _open(real_server)
    try:
        assert "कमला" not in _text(fresh, "followup_corrected")
    finally:
        fresh.connection.close()


def test_oversize_frame_closes_1009(real_server: RealServer) -> None:
    wire = _open(real_server)
    wire.send_bytes(bytes(70000))
    with pytest.raises(ConnectionClosed) as closed:
        wire.connection.recv(timeout=10)
    assert closed.value.rcvd is not None and closed.value.rcvd.code == 1009


def test_audio_never_written(real_server: RealServer) -> None:
    wire = _open(real_server)
    try:
        _text(wire, "danger_bp")
    finally:
        wire.connection.close()
    below = list(real_server.data_dir.rglob("*"))
    assert {p.name for p in below if p.is_file()} <= ALLOWED_FILES
    assert not [p for p in below if p.suffix in {".pcm", ".wav"}]
