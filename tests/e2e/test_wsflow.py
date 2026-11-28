import pathlib
import sys
import wave

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import wsflow


def _wav(path, rate, channels):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(rate * channels * 2))  # 1 s of silence


def test_wav_pcm_one_second_is_32000_bytes(tmp_path):
    _wav(tmp_path / "ok.wav", 16000, 1)
    assert len(wsflow.wav_pcm(str(tmp_path / "ok.wav"))) == 32000


@pytest.mark.parametrize("rate,channels", [(44100, 1), (16000, 2)])
def test_wav_pcm_rejects_other_formats(tmp_path, rate, channels):
    _wav(tmp_path / "bad.wav", rate, channels)
    with pytest.raises(ValueError):
        wsflow.wav_pcm(str(tmp_path / "bad.wav"))


def test_run_clip_streams_danger_bp_through_the_server(base_url):
    res = wsflow.run_clip(
        base_url.replace("http", "ws", 1) + "/ws/stt",
        str(ROOT / "fixtures/audio/danger_bp.wav"),
    )
    assert res["error"] is None and res["ready"]["t"] == "ready"
    assert res["turn_end"]["text"].strip()
