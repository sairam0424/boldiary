"""Standard-library DSP for the speech benchmark: noise, a phone line, competing speech.

Every function takes and returns ``bytes`` of mono 16 kHz s16le PCM and is pure: the same input and
seed give the same bytes. A level ("SNR") is always taken against the RMS of the speech between its
first and last audible sample, so the silence a voice leaves around a sentence does not lower it.
Audio that is empty or all zeros has no level to be relative to and is returned unchanged.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from collections.abc import Callable, Sequence
from pathlib import Path

RATE = 16000
INT16_MIN, INT16_MAX = -32768, 32767
SILENCE_FRACTION = 0.02  # a sample under this share of the peak is silence at the clip edges
PHONE_LOW_HZ, PHONE_HIGH_HZ = 300.0, 3400.0
PHONE_SECTIONS = 2  # one-pole sections cascaded per band edge
PHONE_DECIMATION = 2  # 16 kHz down to 8 kHz and back up
SILENCE_SECONDS = 3.0  # the length of the silence control

Filter = Callable[[Sequence[float], float], list[float]]


def _unpack(pcm: bytes) -> list[int]:
    if len(pcm) % 2:
        raise ValueError(f"16-bit audio has an even number of bytes, got {len(pcm)}")
    return list(struct.unpack(f"<{len(pcm) // 2}h", pcm))


def _pack(values: Sequence[float]) -> bytes:
    clipped = [max(INT16_MIN, min(INT16_MAX, round(value))) for value in values]
    return struct.pack(f"<{len(clipped)}h", *clipped)


def _rms(values: Sequence[float]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def _audible(values: Sequence[int]) -> Sequence[int]:
    """The stretch from the first to the last sample that is not near silence."""
    peak = max((abs(v) for v in values), default=0)
    if peak == 0:
        return []
    floor = SILENCE_FRACTION * peak
    loud = [i for i, v in enumerate(values) if abs(v) >= floor]
    return values[loud[0] : loud[-1] + 1]


def speech_rms(pcm: bytes) -> float:
    """RMS of the audible stretch of ``pcm`` (0.0 for empty or all-zero audio)."""
    return _rms(_audible(_unpack(pcm)))


def silence(seconds: float) -> bytes:
    """``seconds`` of zero samples."""
    return bytes(round(seconds * RATE) * 2)


def write_wav(path: Path, pcm: bytes) -> None:
    """Write ``pcm`` as a mono 16-bit 16 kHz WAV file."""
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes(pcm)


# --- white noise ---------------------------------------------------------------------------------


def add_white_noise(pcm: bytes, snr_db: float, seed: int) -> bytes:
    """``pcm`` plus Gaussian white noise whose RMS is ``snr_db`` below the speech RMS."""
    values = _unpack(pcm)
    level = _rms(_audible(values))
    if level == 0.0:
        return pcm
    rng = random.Random(seed)
    noise = [rng.gauss(0.0, 1.0) for _ in values]
    scale = level / 10 ** (snr_db / 20) / _rms(noise)  # the draw is rescaled to the exact RMS
    return _pack([v + n * scale for v, n in zip(values, noise, strict=True)])


# --- competing speech ----------------------------------------------------------------------------


def _fit(values: Sequence[int], length: int) -> list[int]:
    """``values`` repeated or cut to exactly ``length`` samples."""
    if not values:
        return []
    repeats = -(-length // len(values))
    return (list(values) * repeats)[:length]


def mix_competing(speech: bytes, other: bytes, snr_db: float) -> bytes:
    """``speech`` with ``other`` mixed in ``snr_db`` below it, from the first sample on.

    ``other`` is repeated when it is shorter than the speech and cut when it is longer.
    """
    base = _unpack(speech)
    rival = _fit(_unpack(other), len(base))
    level, rival_level = _rms(_audible(base)), _rms(_audible(rival))
    if level == 0.0 or rival_level == 0.0:
        return speech
    scale = level / 10 ** (snr_db / 20) / rival_level
    return _pack([b + r * scale for b, r in zip(base, rival, strict=True)])


# --- the phone line ------------------------------------------------------------------------------


def _low_pass(values: Sequence[float], cutoff_hz: float) -> list[float]:
    """One-pole low-pass (bilinear transform, so the corner lands on ``cutoff_hz``)."""
    k = math.tan(math.pi * cutoff_hz / RATE)
    gain, feedback = k / (1 + k), (1 - k) / (1 + k)
    out: list[float] = []
    prev_in = prev_out = 0.0
    for value in values:
        prev_out = gain * (value + prev_in) + feedback * prev_out
        prev_in = value
        out.append(prev_out)
    return out


def _high_pass(values: Sequence[float], cutoff_hz: float) -> list[float]:
    k = math.tan(math.pi * cutoff_hz / RATE)
    gain, feedback = 1 / (1 + k), (1 - k) / (1 + k)
    out: list[float] = []
    prev_in = prev_out = 0.0
    for value in values:
        prev_out = gain * (value - prev_in) + feedback * prev_out
        prev_in = value
        out.append(prev_out)
    return out


def _cascade(values: Sequence[float], section: Filter, cutoff_hz: float) -> list[float]:
    out = list(values)
    for _ in range(PHONE_SECTIONS):
        out = section(out, cutoff_hz)
    return out


def _up_sample(narrow: Sequence[float], length: int) -> list[float]:
    """Linear interpolation from the 8 kHz samples back to ``length`` samples at 16 kHz."""
    out: list[float] = []
    for i in range(length):
        left, odd = divmod(i, PHONE_DECIMATION)
        right = min(left + 1, len(narrow) - 1)
        out.append(narrow[left] if not odd else (narrow[left] + narrow[right]) / 2)
    return out


def band_limit_phone(pcm: bytes) -> bytes:
    """Narrow-band telephone sound: 300 to 3400 Hz, sampled at 8 kHz and brought back to 16 kHz."""
    values = [float(v) for v in _unpack(pcm)]
    if not values:
        return pcm
    band = _cascade(_cascade(values, _high_pass, PHONE_LOW_HZ), _low_pass, PHONE_HIGH_HZ)
    narrow = band[::PHONE_DECIMATION]  # the low-pass above has already stopped most of what folds
    return _pack(_low_pass(_up_sample(narrow, len(values)), PHONE_HIGH_HZ))
