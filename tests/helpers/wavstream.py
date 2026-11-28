"""Drive the speech WebSocket from a test: send a clip as frames, collect the events."""

from __future__ import annotations

import json
import math
import struct
from typing import Any, Protocol

from app.voice.pcm import SAMPLE_WIDTH, frames

MS_BYTES = 32  # 16 kHz, 16-bit, mono
SILENCE_DBFS = -120.0
FULL_SCALE = 32768.0
END_EVENTS = ("turn_end", "error")


class ClientWire(Protocol):
    """What a test needs from a socket. Starlette's test session already has these methods."""

    def send_json(self, data: Any) -> None: ...

    def send_bytes(self, data: bytes) -> None: ...

    def receive_json(self) -> Any: ...


class SyncSocketWire:
    """A ``websockets`` sync connection, adapted to ``ClientWire``."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def send_json(self, data: Any) -> None:
        self.connection.send(json.dumps(data))

    def send_bytes(self, data: bytes) -> None:
        self.connection.send(data)

    def receive_json(self) -> Any:
        return json.loads(self.connection.recv())


def rms_dbfs(frame: bytes) -> float:
    """Level of 16-bit little-endian PCM in dB below full scale (silence reads -120)."""
    count = len(frame) // SAMPLE_WIDTH
    if count == 0:
        return SILENCE_DBFS
    samples = struct.unpack(f"<{count}h", frame[: count * SAMPLE_WIDTH])
    rms = math.sqrt(sum(s * s for s in samples) / count)
    if rms == 0:
        return SILENCE_DBFS
    return max(SILENCE_DBFS, 20 * math.log10(rms / FULL_SCALE))


def stream_turn(
    wire: ClientWire,
    pcm: bytes,
    *,
    mode: str = "report",
    pad_ms: int = 2000,
    end_turn: bool = False,
) -> list[dict[str, Any]]:
    """Open a turn, send ``pcm`` plus ``pad_ms`` of silence, and read until the turn ends or the
    server reports an error. Returns every event, the last included."""
    wire.send_json({"t": "turn", "mode": mode})
    for frame in frames(pcm + bytes(pad_ms * MS_BYTES)):
        wire.send_bytes(frame)
    if end_turn:
        wire.send_json({"t": "end_turn"})
    events: list[dict[str, Any]] = []
    while True:
        event = wire.receive_json()
        events.append(event)
        if event["t"] in END_EVENTS:
            return events
