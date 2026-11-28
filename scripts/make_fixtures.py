"""Generate the seven sample clips and their manifest with our own Piper voice.

Run: uv run --python 3.12 --with "piper-tts[http]==1.8.0" python scripts/make_fixtures.py

Standard library only. For each clip it runs the Piper command line (the text goes in on standard
input, never in the argument list; nothing here imports piper), converts the result to 16 kHz mono
16-bit PCM with ffmpeg, and pads the start and the end with silence. It exits 1 on any failure.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VOICE = REPO / "models" / "piper" / "hi_IN-priyamvada-medium.onnx"
VOICE_CONFIG = REPO / "models" / "piper" / "hi_IN-priyamvada-medium.onnx.json"
OUT_DIR = REPO / "fixtures" / "audio"
LEAD_MS = 1000
TAIL_MS = 1500
SILENCE_S = 7.0
RATE = 16000
BYTES_PER_MS = RATE * 2 // 1000
RUN_TIMEOUT_S = 180

# id, mode, spoken text, must_contain, danger, English gloss, Hindi gloss
CLIPS = (
    (
        "danger_bp",
        "report",
        "कमला देवी का बीपी एक सौ पचास बटा एक सौ है, सिर में बहुत दर्द है, पीएचसी भेजा",
        ("कमला", "बीपी"),
        True,
        "Sample: high blood pressure and a bad headache",
        "नमूना: ऊँचा बीपी और तेज़ सिरदर्द",
    ),
    (
        "followup_corrected",
        "report",
        "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है, फॉलो अप परसों",
        ("सीता", "बीपी"),
        False,
        "Sample: normal blood pressure with a follow-up",
        "नमूना: सामान्य बीपी और फॉलो अप",
    ),
    (
        "demo_visit_laxmi",
        "report",
        "लक्ष्मी देवी की आज एएनसी जाँच की, बीपी एक सौ पचास बटा सौ, "
        "तेज़ सिरदर्द है और धुंधला दिखता है, पीएचसी भेजा, फॉलो अप कल",
        ("लक्ष्मी", "सिरदर्द"),
        True,
        "Sample: an antenatal visit for Laxmi Devi",
        "नमूना: लक्ष्मी देवी की एएनसी जाँच",
    ),
    (
        "demo_correction_followup",
        "correct",
        "नहीं, फॉलो अप परसों",
        ("नहीं", "परसों"),
        False,
        "Sample: correcting the follow-up date",
        "नमूना: फॉलो अप की तारीख़ सुधारना",
    ),
    (
        "demo_confirm_haan",
        "confirm",
        "हाँ, सही है",
        ("हाँ", "सही"),
        False,
        "Sample: saying yes to confirm",
        "नमूना: हाँ कहकर पक्का करना",
    ),
    (
        "no_fever",
        "report",
        "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है, बुखार नहीं है",
        ("बुखार", "नहीं"),
        False,
        "Sample: a visit that says there is no fever",
        "नमूना: बुखार नहीं है, ऐसी जाँच",
    ),
    (
        "silence",
        "confirm",
        "",
        (),
        False,
        "Sample: silence",
        "नमूना: चुप्पी",
    ),
)


def run(argv: list[str], stdin: bytes | None = None) -> None:
    subprocess.run(argv, input=stdin, check=True, timeout=RUN_TIMEOUT_S, capture_output=True)


def read_pcm(path: Path) -> bytes:
    with wave.open(str(path), "rb") as reader:
        if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, RATE):
            raise ValueError(f"{path.name} is not 16 kHz mono 16-bit")
        return reader.readframes(reader.getnframes())


def write_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes(pcm)


def synthesise(text: str, work: Path) -> bytes:
    raw, mono = work / "raw.wav", work / "mono.wav"
    run(
        [sys.executable, "-m", "piper", "-m", str(VOICE), "-c", str(VOICE_CONFIG), "-f", str(raw)],
        stdin=text.encode("utf-8"),
    )
    run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw)]
        + ["-ar", str(RATE), "-ac", "1", "-sample_fmt", "s16", str(mono)]
    )
    return bytes(LEAD_MS * BYTES_PER_MS) + read_pcm(mono) + bytes(TAIL_MS * BYTES_PER_MS)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    with tempfile.TemporaryDirectory() as tmp:
        for clip_id, mode, text, must, danger, label_en, label_hi in CLIPS:
            pcm = synthesise(text, Path(tmp)) if text else bytes(int(SILENCE_S * RATE) * 2)
            write_wav(OUT_DIR / f"{clip_id}.wav", pcm)
            entries.append(
                {
                    "id": clip_id,
                    "file": f"{clip_id}.wav",
                    "mode": mode,
                    "text": text,
                    "label_hi": label_hi,
                    "label_en": label_en,
                    "origin": "piper",
                    "must_contain": list(must),
                    "expect": {"danger": danger},
                    "duration_ms": len(pcm) // BYTES_PER_MS,
                }
            )
            print(f"{clip_id}: {len(pcm) / (RATE * 2):.1f} s")
    manifest = {"lead_ms": LEAD_MS, "tail_ms": TAIL_MS, "clips": entries}
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        print(f"make_fixtures failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
