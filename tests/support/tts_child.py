"""Build a ``TtsService`` that talks to the fake Piper child, and read the child's request log."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

from app.config import Settings, load_settings
from app.voice.tts import TtsService

FAKE_PIPER = Path(__file__).resolve().parent / "fake_piper.py"
STDERR_FATAL = "FAKE_PIPER_FATAL: cannot open the voice model"


def fake_argv(log: Path, *extra: str) -> list[str]:
    return [sys.executable, str(FAKE_PIPER), "--port", "{port}", "--log", str(log), *extra]


def stub_settings(tmp_path: Path) -> Settings:
    """Settings whose voice file is a stub (the fake child never reads it)."""
    settings = replace(load_settings({}), model_dir=tmp_path / "models", data_dir=tmp_path / "data")
    voice = settings.model_dir / "piper" / f"{settings.piper_voice}.onnx"
    voice.parent.mkdir(parents=True, exist_ok=True)
    voice.write_bytes(b"stub voice")
    return settings


def make_service(tmp_path: Path, log: Path, *extra: str) -> TtsService:
    return TtsService(stub_settings(tmp_path), argv=fake_argv(log, *extra))


def log_lines(log: Path) -> list[str]:
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def starts(log: Path) -> int:
    """How many times the fake child was started."""
    return log_lines(log).count("start")


def posts(log: Path, length: int | None = None) -> int:
    """How many synthesis requests reached the fake child (optionally of one text length)."""
    lines = [line for line in log_lines(log) if line.startswith("post ")]
    if length is None:
        return len(lines)
    return lines.count(f"post {length}")
