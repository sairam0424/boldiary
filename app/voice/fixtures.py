"""The pre-recorded sample clips (canonical contract C6): a manifest and two read-only routes.

The clips are synthetic and the interface labels them "sample". The spoken text stays on the
server: it is what the selftest and the tests compare the recogniser against, and the browser
does not receive it.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response

log = logging.getLogger(__name__)

AUDIO_SUBDIR = "audio"
MANIFEST_NAME = "manifest.json"
WAV_MEDIA_TYPE = "audio/wav"

fixtures_router = APIRouter()


@dataclass(frozen=True, slots=True)
class FixtureClip:
    id: str
    file: str
    mode: str
    text: str
    label_hi: str
    label_en: str
    origin: str
    must_contain: tuple[str, ...]
    expect_danger: bool
    duration_ms: int

    def public(self) -> dict[str, Any]:
        """What the browser may see: no spoken text."""
        return {
            "id": self.id,
            "label_hi": self.label_hi,
            "label_en": self.label_en,
            "mode": self.mode,
            "duration_ms": self.duration_ms,
            "origin": self.origin,
        }


def _clip(row: dict[str, Any]) -> FixtureClip:
    return FixtureClip(
        id=str(row["id"]),
        file=str(row["file"]),
        mode=str(row["mode"]),
        text=str(row["text"]),
        label_hi=str(row["label_hi"]),
        label_en=str(row["label_en"]),
        origin=str(row["origin"]),
        must_contain=tuple(str(word) for word in row["must_contain"]),
        expect_danger=bool(row["expect"]["danger"]),
        duration_ms=int(row["duration_ms"]),
    )


def load_manifest(fixtures_dir: Path) -> tuple[FixtureClip, ...]:
    """The clips listed in ``<fixtures_dir>/audio/manifest.json``. A missing or unreadable manifest
    is logged and gives no clips, so the app still starts."""
    path = fixtures_dir / AUDIO_SUBDIR / MANIFEST_NAME
    if not path.is_file():
        log.warning("no fixture manifest at %s; the sample clips are unavailable", path)
        return ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return tuple(_clip(row) for row in data["clips"])
    except (OSError, ValueError, KeyError, TypeError):
        log.exception("the fixture manifest %s is unreadable", path)
        return ()


def _not_found() -> JSONResponse:
    return JSONResponse({"error": {"code": "not_found"}}, status_code=404)


@fixtures_router.get("/api/fixtures")
def list_fixtures(request: Request) -> list[dict[str, Any]]:
    return [clip.public() for clip in request.app.state.fixtures]


@fixtures_router.get("/fixtures/audio/{clip_id}.wav")
def fixture_audio(clip_id: str, request: Request) -> Response:
    clip = next((c for c in request.app.state.fixtures if c.id == clip_id), None)
    if clip is None:
        return _not_found()
    path = request.app.state.settings.fixtures_dir / AUDIO_SUBDIR / clip.file
    if not path.is_file():
        return _not_found()
    return FileResponse(path, media_type=WAV_MEDIA_TYPE)
