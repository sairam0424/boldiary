import io
import wave

import pytest

from app.voice.pcm import frames, pcm_to_wav, wav_to_pcm16k
from tests.helpers.wer import wer


def _wav(channels: int, width: int, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(bytes(channels * width * 160))
    return buf.getvalue()


def test_wav_roundtrip_16k() -> None:
    pcm = b"\x01\x00" * 1600
    assert wav_to_pcm16k(pcm_to_wav(pcm)) == pcm


@pytest.mark.parametrize(
    "wav",
    [_wav(2, 2, 16000), _wav(1, 1, 16000), _wav(1, 2, 22050)],
    ids=["stereo", "8-bit", "22050-hz"],
)
def test_wav_to_pcm16k_rejects(wav: bytes) -> None:
    with pytest.raises(ValueError):
        wav_to_pcm16k(wav)


def test_frames_are_3200_bytes_and_even() -> None:
    assert [len(f) for f in frames(bytes(8000))] == [3200, 3200, 1600]


def test_wer_one_substitution() -> None:
    assert wer("a b c", "a x c") == pytest.approx(1 / 3)


def test_wer_empty_reference_raises() -> None:
    with pytest.raises(ValueError):
        wer("", "a b")
