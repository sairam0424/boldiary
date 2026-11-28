"""Reading the FLEURS clips: 16 kHz mono WAV files that hold 32-bit float samples.

``scripts/wsflow.py`` streams only 16-bit PCM and Python 3.12's ``wave`` cannot open a float WAV, so
each clip is converted to 16-bit PCM before it is streamed. The conversion is plain scaling by 32768
with clipping at the 16-bit limits (no dither, no resampling, no gain change).
"""

from __future__ import annotations

import struct
from pathlib import Path

RATE = 16000
BYTES_PER_SECOND = RATE * 2
FORMAT_PCM, FORMAT_FLOAT = 1, 3
INT16_MIN, INT16_MAX = -32768, 32767
RIFF_HEADER = 12
CHUNK_HEADER = 8


def _chunks(data: bytes) -> dict[bytes, bytes]:
    """The ``fmt `` and ``data`` chunks of a RIFF/WAVE file (the data size may overstate)."""
    if data[:4] != b"RIFF" or data[8:RIFF_HEADER] != b"WAVE":
        raise ValueError("not a RIFF/WAVE file")
    found: dict[bytes, bytes] = {}
    pos = RIFF_HEADER
    while pos + CHUNK_HEADER <= len(data) and b"data" not in found:
        name, size = struct.unpack_from("<4sI", data, pos)
        start = pos + CHUNK_HEADER
        found[name] = data[start : start + size]
        pos = start + size + (size & 1)
    return found


def read_pcm16(path: Path) -> bytes:
    """Mono 16 kHz s16le PCM of a 16-bit PCM or a 32-bit float WAV; anything else is refused."""
    chunks = _chunks(path.read_bytes())
    if len(chunks.get(b"fmt ", b"")) < 16 or b"data" not in chunks:
        raise ValueError("the WAV file has no fmt or data chunk")
    tag, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", chunks[b"fmt "])
    if (channels, rate) != (1, RATE):
        raise ValueError(f"need 16 kHz mono, got {rate} Hz and {channels} channel(s)")
    body = chunks[b"data"]
    if (tag, bits) == (FORMAT_PCM, 16):
        return body[: len(body) // 2 * 2]
    if (tag, bits) != (FORMAT_FLOAT, 32):
        raise ValueError(f"need 16-bit PCM or 32-bit float samples, got format {tag}, {bits} bits")
    count = len(body) // 4
    floats = struct.unpack(f"<{count}f", body[: count * 4])
    scaled = [max(INT16_MIN, min(INT16_MAX, round(value * 32768))) for value in floats]
    return struct.pack(f"<{count}h", *scaled)
