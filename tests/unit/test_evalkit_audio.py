"""The stdlib DSP of the speech benchmark: noise at a set SNR, a phone band, competing speech."""

import math
import struct

import pytest
from scripts.evalkit.audio import (
    RATE,
    add_white_noise,
    band_limit_phone,
    mix_competing,
    silence,
    speech_rms,
)

INT16_MIN, INT16_MAX = -32768, 32767


def _samples(pcm: bytes) -> list[int]:
    return list(struct.unpack(f"<{len(pcm) // 2}h", pcm))


def _pcm(values: list[int]) -> bytes:
    return struct.pack(f"<{len(values)}h", *values)


def _rms(values: list[float]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values))


def _tone(freq: float, seconds: float, amplitude: float = 8000.0) -> bytes:
    count = int(RATE * seconds)
    return _pcm([round(amplitude * math.sin(2 * math.pi * freq * i / RATE)) for i in range(count)])


def _padded_tone() -> bytes:
    """Half a second of zeros, one second of tone, half a second of zeros."""
    zeros = bytes(RATE)  # 0.5 s of s16le at 16 kHz
    return zeros + _tone(440, 1.0) + zeros


def _db(ratio: float) -> float:
    return 20 * math.log10(ratio)


def _level_change_db(source: bytes, result: bytes) -> float:
    """Level of `result` against `source` in dB, measured away from the filter start-up."""
    before, after = _samples(source)[2000:-2000], _samples(result)[2000:-2000]
    return _db(_rms([float(v) for v in after]) / _rms([float(v) for v in before]))


# --- white noise ---------------------------------------------------------------------------------


@pytest.mark.parametrize("snr_db", [20.0, 10.0, 5.0])
def test_white_noise_hits_the_requested_snr_ignoring_the_silence_around_the_speech(snr_db):
    speech = _padded_tone()
    noisy = add_white_noise(speech, snr_db, seed=1)
    noise = [float(n - s) for n, s in zip(_samples(noisy), _samples(speech), strict=True)]
    tone_rms = _rms([float(v) for v in _samples(speech)[RATE // 2 : -RATE // 2]])
    assert _db(tone_rms / _rms(noise)) == pytest.approx(snr_db, abs=0.5)


def test_white_noise_is_the_same_for_one_seed_and_different_for_another():
    speech = _tone(300, 0.5)
    assert add_white_noise(speech, 10.0, seed=7) == add_white_noise(speech, 10.0, seed=7)
    assert add_white_noise(speech, 10.0, seed=7) != add_white_noise(speech, 10.0, seed=8)


def test_white_noise_keeps_the_length_and_never_leaves_the_int16_range():
    loud = _tone(200, 0.5, amplitude=32000.0)
    noisy = add_white_noise(loud, 5.0, seed=3)
    values = _samples(noisy)
    assert len(noisy) == len(loud)
    assert all(INT16_MIN <= v <= INT16_MAX for v in values)
    assert max(values) == INT16_MAX or min(values) == INT16_MIN  # the loud input did clip


def test_speech_rms_ignores_leading_and_trailing_silence():
    assert speech_rms(_padded_tone()) == pytest.approx(8000 / math.sqrt(2), rel=0.01)


# --- the phone line ------------------------------------------------------------------------------


@pytest.mark.parametrize("freq", [100.0, 6000.0])
def test_phone_band_cuts_a_tone_outside_300_to_3400_hz_by_at_least_10_db(freq):
    tone = _tone(freq, 1.0)
    assert _level_change_db(tone, band_limit_phone(tone)) <= -10.0


def test_phone_band_passes_a_1_khz_tone_within_3_db():
    tone = _tone(1000.0, 1.0)
    assert abs(_level_change_db(tone, band_limit_phone(tone))) <= 3.0


def test_phone_band_keeps_the_length_and_the_range():
    loud = _tone(1000.0, 0.5, amplitude=32000.0)
    out = band_limit_phone(loud)
    assert len(out) == len(loud)
    assert all(INT16_MIN <= v <= INT16_MAX for v in _samples(out))


def test_phone_band_keeps_an_odd_number_of_samples():
    odd = _pcm([1000, -1000, 2000, -2000, 500])
    assert len(band_limit_phone(odd)) == len(odd)


# --- competing speech ----------------------------------------------------------------------------


@pytest.mark.parametrize("snr_db", [10.0, 5.0])
def test_competing_speech_hits_the_requested_snr(snr_db):
    speech, other = _tone(440, 1.0), _tone(310, 1.0, amplitude=3000.0)
    mixed = _samples(mix_competing(speech, other, snr_db))
    extra = [float(m - s) for m, s in zip(mixed, _samples(speech), strict=True)]
    assert _db((8000 / math.sqrt(2)) / _rms(extra)) == pytest.approx(snr_db, abs=0.5)


@pytest.mark.parametrize("seconds", [0.3, 2.5])
def test_competing_speech_shorter_or_longer_than_the_speech_still_fits_it(seconds):
    speech, other = _tone(440, 1.0), _tone(310, seconds, amplitude=3000.0)
    mixed = mix_competing(speech, other, 10.0)
    assert len(mixed) == len(speech)
    extra = [float(m - s) for m, s in zip(_samples(mixed), _samples(speech), strict=True)]
    assert _db((8000 / math.sqrt(2)) / _rms(extra)) == pytest.approx(10.0, abs=0.5)
    assert all(INT16_MIN <= v <= INT16_MAX for v in _samples(mixed))


def test_competing_speech_never_overflows_int16():
    loud = _tone(440, 0.5, amplitude=32000.0)
    mixed = mix_competing(loud, _tone(310, 0.5, amplitude=32000.0), 5.0)
    assert all(INT16_MIN <= v <= INT16_MAX for v in _samples(mixed))


# --- nothing to work on --------------------------------------------------------------------------


def test_empty_and_all_zero_input_do_not_crash():
    zeros = bytes(2000)
    assert add_white_noise(b"", 10.0, seed=1) == b""
    assert band_limit_phone(b"") == b""
    assert mix_competing(b"", _tone(310, 0.1), 10.0) == b""
    assert speech_rms(b"") == 0.0
    assert speech_rms(zeros) == 0.0
    # silence has no level, so a level relative to it is undefined: it stays silent
    assert add_white_noise(zeros, 10.0, seed=1) == zeros
    assert band_limit_phone(zeros) == zeros
    assert mix_competing(zeros, _tone(310, 0.1), 10.0) == zeros
    assert mix_competing(_tone(440, 0.1), b"", 10.0) == _tone(440, 0.1)
    assert mix_competing(_tone(440, 0.1), bytes(100), 10.0) == _tone(440, 0.1)


@pytest.mark.parametrize("function", [lambda b: add_white_noise(b, 10.0, seed=1), band_limit_phone])
def test_an_odd_number_of_bytes_is_not_16_bit_audio(function):
    with pytest.raises(ValueError):
        function(b"\x01\x02\x03")


def test_silence_is_zero_samples_of_the_requested_length():
    assert silence(3.0) == bytes(3 * RATE * 2)
    assert silence(0.0) == b""
