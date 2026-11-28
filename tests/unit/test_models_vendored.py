import hashlib
from pathlib import Path

from app.config import PIPER_VOICE, VOSK_MODEL

MODELS = Path(__file__).resolve().parents[2] / "models"

VOSK_ZIP = f"vosk/{VOSK_MODEL}.zip"
PIPER_ONNX = f"piper/{PIPER_VOICE}.onnx"
PIPER_JSON = f"piper/{PIPER_VOICE}.onnx.json"

EXPECTED_SIZES = {
    "vosk/vosk-model-small-hi-0.22.zip": 44_458_845,
    "piper/hi_IN-priyamvada-medium.onnx": 63_516_050,
    "piper/hi_IN-priyamvada-medium.onnx.json": 4_973,
}
VOSK_ZIP_MD5 = "80f1265262c9a8a515f2707498e1b485"
PIPER_ONNX_SHA256 = "aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88"


def read_sums() -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in (MODELS / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, path = line.partition("  ")
        sums[path.strip()] = digest.strip()
    return sums


def digest_of(path: Path, algorithm: str) -> str:
    h = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_sums_file_lists_exactly_the_three_vendored_files():
    sums = read_sums()
    assert set(sums) == set(EXPECTED_SIZES)
    assert sums[PIPER_ONNX] == PIPER_ONNX_SHA256
    assert all(len(d) == 64 for d in sums.values())
    assert digest_of(MODELS / VOSK_ZIP, "md5") == VOSK_ZIP_MD5


def test_every_file_matches_its_size_and_listed_sum():
    for path, digest in read_sums().items():
        file = MODELS / path
        assert file.stat().st_size == EXPECTED_SIZES[path], path
        assert digest_of(file, "sha256") == digest, path


def test_file_names_match_the_configured_model_and_voice():
    assert Path(PIPER_ONNX).stem == PIPER_VOICE
    assert Path(VOSK_ZIP).stem == VOSK_MODEL
    assert (MODELS / PIPER_ONNX).is_file()
    assert (MODELS / PIPER_JSON).is_file()
    assert (MODELS / VOSK_ZIP).is_file()


def test_models_doc_carries_licences_and_sources():
    text = (MODELS / "MODELS.md").read_text(encoding="utf-8")
    for needle in (
        "CC BY-NC-SA 4.0",
        "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        "Apache-2.0",
        "613b6e5ad36ddca4e70e171957291483dc244d9f",
        "https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip",
    ):
        assert needle in text, needle
