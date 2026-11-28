"""FastAPI application: the static main screen and the health endpoints.

Later tasks extend ``lifespan`` (they register ``db``, ``stt`` and ``tts`` there) and include
their own routers. The main screen is served whatever the state of those components.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import Settings, load_settings
from app.health import ReadinessRegistry, SessionCounter, current_rss_mb
from app.security import install_security

STATIC_DIR = Path(__file__).resolve().parent / "static"
UNREGISTERED = "unavailable"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="BolDiary",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings if settings is not None else load_settings()
    app.state.readiness = ReadinessRegistry()
    app.state.sessions = SessionCounter()
    install_security(app)

    @app.get("/", include_in_schema=False)
    async def main_screen() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/healthz", include_in_schema=False)
    async def healthz(request: Request) -> JSONResponse:
        components = request.app.state.readiness.snapshot()
        return JSONResponse(
            {
                "status": "ok",
                "version": __version__,
                "stt": components.get("stt", UNREGISTERED),
                "tts": components.get("tts", UNREGISTERED),
                "active_sessions": request.app.state.sessions.count,
                "rss_mb": round(current_rss_mb(), 1),
            }
        )

    @app.get("/readyz", include_in_schema=False)
    async def readyz(request: Request) -> JSONResponse:
        readiness: ReadinessRegistry = request.app.state.readiness
        ready = readiness.is_ready()
        return JSONResponse(
            {"ready": ready, "components": readiness.snapshot()},
            status_code=200 if ready else 503,
        )

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
