"""The speech routes (canonical contract C4): ``POST /api/tts`` and ``GET /tts/<key>.wav``.

A fixed app phrase is stored on disk and served with a year-long cache header. Any other text is a
read-back that names a patient: it stays in memory and is served ``no-store``.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from app.api import ApiError
from app.voice.tts import WARM_PHRASES, TtsService, TtsUnavailable

MAX_TTS_CHARS = 600
WAV_MEDIA_TYPE = "audio/wav"
CACHE_CONTROL_FIXED = "public, max-age=31536000, immutable"
CACHE_CONTROL_PRIVATE = "no-store"

tts_router = APIRouter()


class TtsIn(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=MAX_TTS_CHARS)]

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text is blank")
        return value


@tts_router.post("/api/tts")
async def synthesize(body: TtsIn, request: Request) -> dict[str, Any]:
    tts: TtsService = request.app.state.tts
    try:
        result = await tts.speak(body.text, persist=body.text in WARM_PHRASES)
    except TtsUnavailable as error:
        raise ApiError(503, "tts_unavailable", fallback="browser") from error
    return {"key": result.key, "url": result.url, "cached": result.cached, "engine": result.engine}


@tts_router.get("/tts/{key}.wav")
async def audio(key: str, request: Request) -> Response:
    tts: TtsService = request.app.state.tts
    entry = tts.store.get(key)
    if entry is None:
        raise ApiError(404, "not_found")
    wav, persistent = entry
    cache_control = CACHE_CONTROL_FIXED if persistent else CACHE_CONTROL_PRIVATE
    return Response(wav, media_type=WAV_MEDIA_TYPE, headers={"Cache-Control": cache_control})
