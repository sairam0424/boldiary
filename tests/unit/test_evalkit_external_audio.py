"""Reading FLEURS-style clips: 16 kHz mono WAV files that hold 32-bit float samples."""

import struct
import wave
from pathlib import Path
from typing import Any

import pytest
from scripts.eval_external import stream_clip
from scripts.evalkit.external_audio import read_pcm16
from scripts.evalkit.external_score import FAILED, SCORED


def fmt(tag: int, channels: int, rate: int, bits: int, extra: bytes = b"") -> bytes:
    align = channels * bits // 8
    return struct.pack("<HHIIHH", tag, channels, rate, rate * align, align, bits) + extra


def riff(
    fmt_body: bytes, data: bytes, *, between: bytes = b"", data_size: int | None = None
) -> bytes:
    size = len(data) if data_size is None else data_size
    chunks = b"fmt " + struct.pack("<I", len(fmt_body)) + fmt_body + between
    chunks += b"data" + struct.pack("<I", size) + data
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks


def floats(*values: float) -> bytes:
    return struct.pack(f"<{len(values)}f", *values)


def ints(pcm: bytes) -> tuple[int, ...]:
    return struct.unpack(f"<{len(pcm) // 2}h", pcm)


def written(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / "clip.wav"
    path.write_bytes(content)
    return path


def test_a_float_clip_is_scaled_to_16_bit_and_clipped_at_the_limits(tmp_path):
    body = floats(0.0, 0.5, -0.5, 1.0, -1.0, 2.0, -2.0)
    fact = b"fact" + struct.pack("<II", 4, 7)  # a chunk before data, like the FLEURS files
    content = riff(fmt(3, 1, 16000, 32, b"\x00\x00"), body, between=fact)
    assert ints(read_pcm16(written(tmp_path, content))) == (
        0,
        16384,
        -16384,
        32767,
        -32768,
        32767,
        -32768,
    )


def test_a_16_bit_clip_passes_through_and_a_dangling_byte_is_dropped(tmp_path):
    samples = struct.pack("<3h", 1, -2, 3)
    assert read_pcm16(written(tmp_path, riff(fmt(1, 1, 16000, 16), samples))) == samples
    assert read_pcm16(written(tmp_path, riff(fmt(1, 1, 16000, 16), samples + b"\x07"))) == samples


def test_a_data_size_that_overstates_the_file_is_clamped(tmp_path):
    content = riff(fmt(3, 1, 16000, 32), floats(0.25, -0.25), data_size=4_000_000)
    assert ints(read_pcm16(written(tmp_path, content))) == (8192, -8192)


@pytest.mark.parametrize(
    ("content", "needle"),
    [
        (b"not a wav file at all", "RIFF"),
        (riff(fmt(3, 2, 16000, 32), floats(0.0, 0.0)), "mono"),
        (riff(fmt(3, 1, 44100, 32), floats(0.0)), "16 kHz"),
        (riff(fmt(3, 1, 16000, 64), bytes(8)), "32-bit float"),
        (riff(fmt(0xFFFE, 1, 16000, 32), floats(0.0)), "32-bit float"),
        (riff(fmt(1, 1, 16000, 24), bytes(3)), "16-bit PCM"),
        (b"RIFF\x04\x00\x00\x00WAVE", "no fmt"),
    ],
)
def test_anything_else_is_refused_with_a_clear_reason(tmp_path, content, needle):
    with pytest.raises(ValueError, match=needle):
        read_pcm16(written(tmp_path, content))


# --- what the runner is handed -------------------------------------------------------------------


def _answer() -> dict[str, Any]:
    return {
        "ready": {"max_turn_s": 60},
        "turn_end": {"text": "x", "reason": "silence"},
        "error": None,
    }


def test_stream_clip_hands_the_runner_a_16_bit_wav_and_removes_the_copy(tmp_path):
    clip, work = tmp_path / "a.wav", tmp_path / "work"
    clip.write_bytes(riff(fmt(3, 1, 16000, 32), floats(*([0.25] * 8000))))
    work.mkdir()
    seen: list[tuple[str, int, int, int, int]] = []

    def runner(url: str, path: str, **_: Any) -> dict[str, Any]:
        with wave.open(path, "rb") as reader:  # wsflow needs exactly this: 16 kHz, mono, 16 bit
            shape = (reader.getframerate(), reader.getnchannels(), reader.getsampwidth())
            seen.append((Path(path).name, *shape, reader.getnframes()))
        return _answer()

    run, limit = stream_clip(runner, "ws://h/ws/stt", clip, work, lambda seconds: None)
    assert seen == [("a.wav", 16000, 1, 2, 8000)]
    assert (run.status, run.seconds, limit) == (SCORED, 0.5, 60)
    assert list(work.iterdir()) == []


def test_stream_clip_fails_a_clip_it_cannot_read_without_calling_the_server(tmp_path):
    clip = tmp_path / "b.wav"
    clip.write_bytes(b"junk")

    def runner(url: str, path: str, **_: Any) -> dict[str, Any]:
        raise AssertionError("the server must not be asked about unreadable audio")

    run, limit = stream_clip(runner, "ws://h/ws/stt", clip, tmp_path, lambda seconds: None)
    assert (run.status, run.reason, run.seconds, limit) == (
        FAILED,
        "audio: not a RIFF/WAVE file",
        None,
        None,
    )
