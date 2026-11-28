"""Measure the speech pipeline on ten real-voice clips (T20).

Usage: python scripts/real_clips.py [--url http://localhost:3000]

Prints one line per clip and a last line
``n=10 mean_wer=<f> danger_recall=<a>/<b> false_alarms=<c>``.
Exit 1 when a clip is missing or is not 16 kHz mono 16-bit of 2 to 20 s; exit 2 when the
server cannot be reached; exit 0 otherwise, whatever the WER.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

MANIFEST = ROOT / "fixtures" / "real" / "manifest.json"
EXPECTED_RATE = 16000
EXPECTED_CHANNELS = 1
EXPECTED_WIDTH = 2
MIN_SECONDS = 2.0
MAX_SECONDS = 20.0
HTTP_TIMEOUT_S = 30.0


def clip_problem(path: Path) -> str | None:
    """Why this WAV cannot be measured, or None when it can."""
    if not path.is_file():
        return "missing"
    try:
        with wave.open(str(path), "rb") as reader:
            rate = reader.getframerate()
            channels = reader.getnchannels()
            width = reader.getsampwidth()
            seconds = reader.getnframes() / rate if rate else 0.0
    except (wave.Error, EOFError) as exc:
        return f"not a readable WAV: {exc}"
    if rate != EXPECTED_RATE:
        return f"rate {rate} Hz, need {EXPECTED_RATE}"
    if channels != EXPECTED_CHANNELS:
        return f"{channels} channels, need {EXPECTED_CHANNELS}"
    if width != EXPECTED_WIDTH:
        return f"{width * 8}-bit samples, need 16-bit"
    if not MIN_SECONDS <= seconds <= MAX_SECONDS:
        return f"{seconds:.1f} s long, need {MIN_SECONDS:g} to {MAX_SECONDS:g} s"
    return None


def load_clips() -> list[dict[str, Any]]:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    clips: list[dict[str, Any]] = data["clips"]
    return clips


def validate(clips: list[dict[str, Any]]) -> bool:
    """Print one line per clip that cannot be measured; True when all can."""
    ok = True
    for clip in clips:
        path = ROOT / clip["file"]
        problem = clip_problem(path)
        if problem == "missing":
            print(f"missing clip: {clip['file']}")
            ok = False
        elif problem is not None:
            print(f"bad clip: {clip['file']} ({problem})")
            ok = False
    return ok


def ws_url(base: str) -> str:
    parts = urlsplit(base)
    scheme = "wss" if parts.scheme == "https" else "ws"
    return f"{scheme}://{parts.netloc}/ws/stt"


def extract_red(base: str, text: str) -> list[str]:
    """The red danger-sign codes the server finds in `text` (C4: POST /api/extract)."""
    request = urllib.request.Request(
        base.rstrip("/") + "/api/extract",
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:
        body = json.loads(response.read().decode("utf-8"))
    red: list[str] = body.get("red", [])
    return red


def measure(base: str, clips: list[dict[str, Any]]) -> None:
    """Print the per-clip lines and the summary line."""
    import wsflow  # after validation, so the missing-clip run needs no server library

    from tests.helpers.wer import wer

    url = ws_url(base)
    wers: list[float] = []
    danger_total = 0
    danger_hit = 0
    false_alarms = 0
    for clip in clips:
        result = wsflow.run_clip(url, str(ROOT / clip["file"]))
        turn_end = result.get("turn_end") or {}
        heard = str(turn_end.get("text", ""))
        score = wer(clip["ref"], heard)  # wer normalises both sides
        red = extract_red(base, heard)
        flagged = bool(red)
        wers.append(score)
        if clip["danger"]:
            danger_total += 1
            danger_hit += int(flagged)
        else:
            false_alarms += int(flagged)
        print(
            f"{clip['id']} wer={score:.3f} danger={'yes' if flagged else 'no'}"
            f" (expected {'yes' if clip['danger'] else 'no'}) heard={heard!r}"
        )
    mean_wer = sum(wers) / len(wers)
    print(
        f"n={len(clips)} mean_wer={mean_wer:.3f}"
        f" danger_recall={danger_hit}/{danger_total} false_alarms={false_alarms}"
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Measure the ten real-voice clips.")
    parser.add_argument("--url", default="http://localhost:3000")
    args = parser.parse_args(argv)
    clips = load_clips()
    if not validate(clips):
        return 1
    try:
        measure(args.url, clips)
    except (OSError, urllib.error.URLError) as exc:
        print(f"cannot reach {args.url}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
