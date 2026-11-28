"""Audio helpers for the speech round-trip test."""

from __future__ import annotations

import io
import struct
import wave

TARGET_RATE = 16000
SAMPLE_WIDTH = 2
INT16_MIN = -32768
INT16_MAX = 32767


def to_pcm16k(wav: bytes) -> bytes:
    """Mono 16-bit PCM at 16 kHz from a WAV of any rate (linear interpolation).

    Good enough for the Piper to Vosk round trip; it is not a general resampler.
    """
    with wave.open(io.BytesIO(wav), "rb") as reader:
        if reader.getsampwidth() != SAMPLE_WIDTH or reader.getnchannels() != 1:
            raise ValueError("expected mono 16-bit audio")
        rate = reader.getframerate()
        raw = reader.readframes(reader.getnframes())
    samples = struct.unpack(f"<{len(raw) // SAMPLE_WIDTH}h", raw)
    if rate == TARGET_RATE or not samples:
        return raw
    count = int(len(samples) * TARGET_RATE / rate)
    step = rate / TARGET_RATE
    out: list[int] = []
    for i in range(count):
        position = i * step
        left = int(position)
        right = min(left + 1, len(samples) - 1)
        fraction = position - left
        value = round(samples[left] * (1 - fraction) + samples[right] * fraction)
        out.append(max(INT16_MIN, min(INT16_MAX, value)))
    return struct.pack(f"<{len(out)}h", *out)
