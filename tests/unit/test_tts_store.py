import shutil
from pathlib import Path

from app.voice.pronounce import PRONOUNCE_VERSION, to_spoken
from app.voice.tts import WARM_PHRASES, WavStore, cache_key, child_env

KEY_A = "a" * 32
BASE = {"voice": "v", "onnx_sha8": "12345678", "length_scale": 1.1, "version": PRONOUNCE_VERSION}


def key(spoken="नमस्ते", **overrides):
    return cache_key(spoken, **{**BASE, **overrides})


def test_cache_key_is_32_hex_and_sensitive():
    first = key()
    assert len(first) == 32
    assert all(c in "0123456789abcdef" for c in first)
    assert key() == first
    assert key(voice="w") != first
    assert key(onnx_sha8="87654321") != first
    assert key(length_scale=1.0) != first
    assert key(version=PRONOUNCE_VERSION + 1) != first
    assert key("धन्यवाद") != first


def test_persisted_phrase_survives_new_store(tmp_path: Path):
    WavStore(tmp_path).put(KEY_A, b"RIFFwav", persist=True)
    assert WavStore(tmp_path).get(KEY_A) == (b"RIFFwav", True)


def test_dynamic_phrase_stays_off_disk(tmp_path: Path):
    disk = tmp_path / "cache"
    store = WavStore(disk)
    store.put(KEY_A, b"RIFFwav", persist=False)
    assert store.get(KEY_A) == (b"RIFFwav", False)
    assert not disk.exists() or list(disk.iterdir()) == []
    assert WavStore(disk).get(KEY_A) is None


def test_memory_is_bounded(tmp_path: Path):
    store = WavStore(tmp_path, memory_items=3)
    keys = [f"{i:032x}" for i in range(5)]
    for index, item in enumerate(keys):
        store.put(item, bytes([index]), persist=False)
    assert [store.get(item) for item in keys[:2]] == [None, None]
    assert [store.get(item) for item in keys[2:]] == [(bytes([i]), False) for i in (2, 3, 4)]


def test_put_is_atomic(tmp_path: Path):
    WavStore(tmp_path).put(KEY_A, b"RIFFwav", persist=True)
    assert list(tmp_path.glob("*.tmp")) == []
    assert [p.name for p in tmp_path.iterdir()] == [f"{KEY_A}.wav"]


def test_get_rejects_bad_keys(tmp_path: Path):
    store = WavStore(tmp_path)
    for bad in ("../etc/passwd", "zz", "A" * 32, "a" * 32 + "\n"):
        assert store.get(bad) is None, bad


def test_child_env_drops_secrets():
    env = child_env({"PATH": "/usr/bin", "LANG": "C.UTF-8", "SARVAM_API_KEY": "x", "HOME": "/h"})
    assert set(env) == {"PATH", "LANG", "HOME"}
    assert env["HOME"] != "/h"
    try:
        assert Path(env["HOME"]).is_dir()
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)


def test_warm_phrases_are_speakable():
    assert len(WARM_PHRASES) == 8
    for phrase in WARM_PHRASES:
        assert not any(c.isascii() and c.isalnum() for c in to_spoken(phrase)), phrase
