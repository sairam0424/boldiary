"""FastAPI application: the static main screen and the health endpoints.

Later tasks extend ``lifespan`` (they register ``db``, ``stt`` and ``tts`` there) and include
their own routers. The main screen is served whatever the state of those components.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from app import __version__
from app.api import api_router, install_error_handlers
from app.config import Settings, load_settings
from app.domain.beneficiaries import load_roster
from app.domain.dates import IST
from app.domain.extract import extract
from app.health import PROBE_METHODS, ReadinessRegistry, SessionCounter, current_rss_mb
from app.security import install_security
from app.store import DB_FILE, Store, StoreError
from app.voice.fixtures import fixtures_router, load_manifest
from app.voice.stt import VoskProvider
from app.voice.tts import TtsService
from app.voice.tts_api import tts_router
from app.voice.ws import router as ws_router

STATIC_DIR = Path(__file__).resolve().parent / "static"
UNREGISTERED = "unavailable"
REVALIDATE = "no-cache"  # keep a copy, but ask the server whether it is still current on every use
# The image's Python does not know every font type, so the types are named here.
FONT_TYPES = {".woff2": "font/woff2"}
# The extractor builds its tables on first use. A thread with this name builds them at start-up,
# one visit type at a time (each type has its own set of signs), and with none chosen.
WARM_THREAD_NAME = "boldiary-warm-extractor"
WARM_UP_TEXT = "बीपी एक सौ बीस बटा अस्सी बुखार नहीं है खून आ रहा है"
WARM_UP_VISIT_TYPES: tuple[str | None, ...] = ("antenatal", "newborn", "child", None)

log = logging.getLogger(__name__)


def _open_store(app: FastAPI) -> None:
    """Open the database. A failure leaves the main screen up and the `db` component unavailable."""
    settings: Settings = app.state.settings
    readiness: ReadinessRegistry = app.state.readiness
    try:
        app.state.store = Store.open(settings.data_dir / DB_FILE, roster=app.state.roster)
    except StoreError:
        log.exception("the database could not be opened")
        app.state.reasons["db"] = "open_failed"
        readiness.set_state("db", "unavailable")
        return
    readiness.set_state("db", "ready")


async def _load_stt(app: FastAPI) -> None:
    """Load the speech model in the background. The main screen is up whatever the outcome."""
    stt: VoskProvider = app.state.stt
    try:
        await stt.load()
    except Exception:
        log.exception("the speech model could not be loaded")
        stt.reason = "vosk_load_failed"
        stt.state = "unavailable"
    app.state.reasons["stt"] = stt.reason
    app.state.readiness.set_state("stt", stt.state)


def _publish_tts(app: FastAPI) -> None:
    """Copy the live state of text to speech into the readiness registry and the reasons that
    /api/status shows, so a late failure or a recovery is visible, not only the start-up state."""
    tts: TtsService = app.state.tts
    app.state.reasons["tts"] = tts.reason
    app.state.readiness.set_state("tts", tts.state)


async def _start_tts(app: FastAPI) -> None:
    """Start Piper in the background. The main screen is up whatever the outcome; a failure that
    can pass is retried by the service itself, and every state change reaches the registry."""
    tts: TtsService = app.state.tts
    await tts.start()
    _publish_tts(app)
    log.info("text to speech is %s (%s)", tts.state, tts.reason or "no reason given")
    if tts.state == "ready":
        await tts.warm()


def _warm_extractor(clock: Callable[[], datetime]) -> None:
    """Build the extractor's tables before the first report needs them: the compiled sign phrases
    and their first-word indexes. It runs on its own thread, so neither the main screen nor
    readiness waits for it. A failure only means that the first report pays what it would have
    paid anyway: it is logged by the class of the error (nothing a user said can be in it), never
    raised."""
    try:
        now = clock()
        for visit_type in WARM_UP_VISIT_TYPES:
            extract(WARM_UP_TEXT, now, visit_type)
    except Exception as error:
        log.warning("the extractor could not be warmed up (%s)", type(error).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # One roster serves the database and the extraction: with the demo off there are no households,
    # so no demo name may be matched either.
    app.state.roster = load_roster() if app.state.settings.seed_demo else ()
    app.state.selftest_lock = asyncio.Lock()
    app.state.background = []
    app.state.readiness.register("db", required=True)
    _open_store(app)
    app.state.readiness.register("stt", required=True)
    app.state.background.append(asyncio.create_task(_load_stt(app)))
    app.state.readiness.register("tts", required=False)
    app.state.tts.subscribe(partial(_publish_tts, app))
    app.state.background.append(asyncio.create_task(_start_tts(app)))
    threading.Thread(
        target=_warm_extractor, args=(app.state.clock,), name=WARM_THREAD_NAME, daemon=True
    ).start()
    try:
        yield
    finally:
        tasks: list[asyncio.Task[object]] = app.state.background
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await app.state.tts.stop()
        app.state.stt.close()
        store: Store | None = app.state.store
        if store is not None:
            store.close()


class RevalidatedStaticFiles(StaticFiles):
    """Static files the browser must revalidate on every use, so a rebuilt image is never served
    next to the old files a browser kept. The validators (ETag, Last-Modified) stay, so an
    unchanged file costs a 304. Fonts get their own type."""

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = REVALIDATE
        font_type = FONT_TYPES.get(Path(full_path).suffix.lower())
        if font_type is not None and isinstance(response, FileResponse):
            response.headers["Content-Type"] = font_type
        return response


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
    app.state.clock = lambda: datetime.now(IST)
    app.state.store = None
    app.state.roster = ()
    app.state.reasons = {}
    app.state.fixtures = load_manifest(app.state.settings.fixtures_dir)
    app.state.stt = VoskProvider(app.state.settings)
    app.state.tts = TtsService(app.state.settings)
    install_security(app)
    install_error_handlers(app)
    app.include_router(api_router)
    app.include_router(fixtures_router)
    app.include_router(ws_router)
    app.include_router(tts_router)

    @app.api_route("/", methods=list(PROBE_METHODS), include_in_schema=False)
    async def main_screen() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.api_route("/healthz", methods=list(PROBE_METHODS), include_in_schema=False)
    async def healthz(request: Request) -> JSONResponse:
        components = request.app.state.readiness.snapshot()
        return JSONResponse(
            {
                "status": "ok",
                "version": __version__,
                "db": components.get("db", UNREGISTERED),
                "stt": components.get("stt", UNREGISTERED),
                "tts": components.get("tts", UNREGISTERED),
                "active_sessions": request.app.state.sessions.count,
                "rss_mb": round(current_rss_mb(), 1),
            }
        )

    @app.api_route("/readyz", methods=list(PROBE_METHODS), include_in_schema=False)
    async def readyz(request: Request) -> JSONResponse:
        readiness: ReadinessRegistry = request.app.state.readiness
        ready = readiness.is_ready()
        return JSONResponse(
            {"ready": ready, "components": readiness.snapshot()},
            status_code=200 if ready else 503,
        )

    app.mount("/static", RevalidatedStaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
