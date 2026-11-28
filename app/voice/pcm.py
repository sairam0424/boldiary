"""Raw audio helpers: WAV in and out of 16 kHz mono 16-bit PCM, and frames of a fixed size."""

from __future__ import annotations

import io
import wave
from collections.abc import Iterator

SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2
FRAME_BYTES = 3200  # 100 ms
MAX_FRAME_BYTES = 32000  # one second; the largest frame a client may send


def wav_to_pcm16k(wav: bytes) -> bytes:
    """The PCM of a WAV file that is already 16 kHz, mono, 16-bit. Anything else is a ValueError."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as reader:
            shape = (reader.getnchannels(), reader.getsampwidth(), reader.getframerate())
            if shape != (1, SAMPLE_WIDTH, SAMPLE_RATE) or reader.getcomptype() != "NONE":
                raise ValueError(f"expected 16 kHz mono 16-bit PCM, got {shape}")
            return reader.readframes(reader.getnframes())
    except (wave.Error, EOFError) as error:
        raise ValueError(f"not a readable WAV file: {error}") from error


def pcm_to_wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    """A mono 16-bit WAV file around ``pcm``."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(SAMPLE_WIDTH)
        writer.setframerate(rate)
        writer.writeframes(pcm)
    return buffer.getvalue()


def frames(pcm: bytes, size: int = FRAME_BYTES) -> Iterator[bytes]:
    """Cut ``pcm`` into frames of ``size`` bytes (the last may be shorter). A trailing odd byte is
    half a sample and is dropped, so every frame holds whole samples."""
    if size <= 0 or size % SAMPLE_WIDTH:
        raise ValueError("frame size must be a positive even number of bytes")
    whole = len(pcm) - len(pcm) % SAMPLE_WIDTH
    for start in range(0, whole, size):
        yield pcm[start : min(start + size, whole)]
