"""The REST routes (canonical contract C4).

The server is stateless: the browser holds the draft record and sends it back with each call. Every
error is ``{"error": {"code", ...}}``; a validation failure is 422 ``invalid_request`` and never
echoes the input, because the input is a health record.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import AfterValidator, BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.alternatives import (
    MAX_ALTERNATIVES,
    add_alternative_checks,
    add_alternative_checks_to_reply,
)
from app.domain.confirm import allows_confirm, interpret_reply
from app.domain.correct import apply_command, missing_required
from app.domain.dates import today_ist
from app.domain.extract import extract
from app.domain.normalize import WordConf
from app.domain.readback import build_readback, reply_speech
from app.domain.schema import DangerFlag, Symptom, VisitRecord, VisitType
from app.health import PROBE_METHODS
from app.security import API_PREFIX
from app.selftest import UnknownFixture, run_selftest
from app.store import SavedVisit, Store, StoreError

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 2000
# What a record that comes in over HTTP may hold. A real visit is far below each limit; together
# with the cap on the request body they bound what one request can store. One spoken turn is at most
# MAX_TEXT_CHARS characters, and a first report plus the three corrections a visit may carry is one
# turn each, so 10,000 characters leave room for all of them.
MAX_TRANSCRIPT_CHARS = 10_000
MAX_SYMPTOMS = 60  # four times the 15 terms of the symptom list
MAX_DANGER_SIGNS = 50  # twice the 25 signs of the danger-sign list
MAX_WORDS = 500
MAX_CORRECTIONS = 3
MAX_LIST_LIMIT = 200
DEFAULT_LIST_LIMIT = 50
MODELS_TOTAL = 2
NOT_REGISTERED = "unavailable"
USABLE = ("ready", "degraded")
SAVE_FAILED_HI = "सहेजा नहीं जा सका"
HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}
GENERIC_HTTP_ERROR = "http_error"


class ApiError(Exception):
    """An error the client can act on: an HTTP status, a short code and optional extra fields."""

    def __init__(self, status: int, code: str, **extra: Any) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.extra = extra


def _error_response(
    status: int, code: str, *, headers: Mapping[str, str] | None = None, **extra: Any
) -> JSONResponse:
    return JSONResponse({"error": {"code": code, **extra}}, status_code=status, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, error: ApiError) -> JSONResponse:
        return _error_response(error.status, error.code, **error.extra)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, __: RequestValidationError) -> JSONResponse:
        return _error_response(422, "invalid_request")

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, error: StarletteHTTPException) -> Response:
        # Routing errors (an unknown path, a wrong method) come from Starlette, not from a route.
        # Under /api/ they take the same envelope as every other API error; elsewhere (static files,
        # /tts/, the root) the framework's own answer is kept as it was.
        if not request.url.path.startswith(API_PREFIX):
            return await http_exception_handler(request, error)
        code = HTTP_ERROR_CODES.get(error.status_code, GENERIC_HTTP_ERROR)
        return _error_response(error.status_code, code, headers=error.headers)


class WordConfIn(BaseModel):
    w: str = Field(max_length=100)
    c: float = Field(ge=0, le=1)


def _not_blank(text: str) -> str:
    """Refuse text that is only whitespace. The text itself is passed on unchanged."""
    if not text.strip():
        raise ValueError("text is blank")
    return text


Text = Annotated[str, Field(min_length=1, max_length=MAX_TEXT_CHARS), AfterValidator(_not_blank)]
WordConfs = Annotated[list[WordConfIn], Field(max_length=MAX_WORDS)]
# The other hearings of a voice turn (N-best): each one is a Text, at most MAX_ALTERNATIVES of them.
Alternatives = Annotated[list[Text], Field(max_length=MAX_ALTERNATIVES)]


class BoundedVisitRecord(VisitRecord):
    """A visit record as the API accepts it, with the limits above.

    The limits are here and not on `VisitRecord` because only what arrives over HTTP is untrusted:
    the extractor builds records from text of any length. A string with a length limit is also
    refused when it holds a lone surrogate, which no database can store.
    """

    transcript: Annotated[str, Field(max_length=MAX_TRANSCRIPT_CHARS)]
    symptoms: Annotated[tuple[Symptom, ...], Field(max_length=MAX_SYMPTOMS)] = ()
    danger_signs: Annotated[tuple[DangerFlag, ...], Field(max_length=MAX_DANGER_SIGNS)] = ()


class ExtractIn(BaseModel):
    text: Text
    visit_type: VisitType | None = None
    beneficiary_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,16}$")] | None = None
    word_conf: WordConfs | None = None
    alternatives: Alternatives | None = None


class ReplyIn(BaseModel):
    text: Text
    record: BoundedVisitRecord
    state: Annotated[str, Field(pattern=r"^[a-z-]{1,20}$")]
    word_conf: WordConfs | None = None
    alternatives: Alternatives | None = None


class VisitIn(BaseModel):
    record: BoundedVisitRecord
    confirmed_via: Literal["voice", "button"]
    corrections: Annotated[int, Field(ge=0, le=MAX_CORRECTIONS)]


def _conf(items: list[WordConfIn] | None) -> list[WordConf] | None:
    return None if items is None else [WordConf(w=item.w, c=item.c) for item in items]


def _store(request: Request) -> Store:
    store: Store | None = request.app.state.store
    if store is None:
        raise ApiError(503, "db_unavailable")
    return store


def _visit_json(visit: SavedVisit) -> dict[str, Any]:
    return {
        "id": visit.id,
        "beneficiary_id": visit.beneficiary_id,
        "beneficiary_name": visit.beneficiary_name,
        "visit_date": visit.visit_date,
        "created_at": visit.created_at,
        "transcript": visit.transcript,
        "record": visit.record,
        "danger": visit.danger,
        "confirmed_via": visit.confirmed_via,
        "corrections": visit.corrections,
    }


def _component(request: Request, name: str) -> dict[str, str]:
    state = request.app.state.readiness.snapshot().get(name, NOT_REGISTERED)
    return {"state": state, "reason": request.app.state.reasons.get(name, "")}


api_router = APIRouter(prefix="/api")


@api_router.api_route("/status", methods=list(PROBE_METHODS), include_in_schema=False)
def status(request: Request) -> dict[str, Any]:
    state = request.app.state
    settings = state.settings
    components = state.readiness.snapshot()
    reasons: dict[str, str] = state.reasons
    return {
        "app": "BolDiary",
        "ready": state.readiness.is_ready(),
        "stt": _component(request, "stt"),
        "tts": _component(request, "tts"),
        "models": {
            "loaded": sum(components.get(name) in USABLE for name in ("stt", "tts")),
            "total": MODELS_TOTAL,
        },
        "missing_models": reasons.get("stt") == "model_missing"
        or reasons.get("tts") == "voice_missing",
        "cloud": {"key_set": bool(settings.sarvam_api_key)},
        "offline_ok": True,
        "active_sessions": state.sessions.count,
        "max_sessions": settings.max_sessions,
    }


@api_router.get("/beneficiaries")
def beneficiaries(request: Request) -> list[dict[str, Any]]:
    try:
        rows = _store(request).list_beneficiaries()
    except StoreError as error:
        log.exception("listing beneficiaries failed")
        raise ApiError(503, "db_unavailable") from error
    return [
        {
            "id": row.id,
            "name_hi": row.name_hi,
            "name_en": row.name_en,
            "category": row.category,
            "village": row.village,
            "is_demo": row.is_demo,
            "due_days": row.due_days,
        }
        for row in rows
    ]


def _now(request: Request) -> datetime:
    now: datetime = request.app.state.clock()
    return now


@api_router.post("/extract")
def extract_route(body: ExtractIn, request: Request) -> dict[str, Any]:
    now = _now(request)
    record = extract(
        body.text,
        now,
        visit_type=body.visit_type,
        roster=request.app.state.roster,
        word_conf=_conf(body.word_conf),
        selected_id=body.beneficiary_id,
    )
    record = add_alternative_checks(
        record,
        body.alternatives or (),
        now,
        visit_type=body.visit_type,
        roster=request.app.state.roster,
        selected_id=body.beneficiary_id,
    )
    return {
        "record": record.model_dump(mode="json"),
        "readback_hi": build_readback(record, today_ist(now)).text,
        "red": list(record.red_codes),
        "missing": list(missing_required(record)),
    }


def _require_zoned_time(record: VisitRecord) -> None:
    """A reference time with no zone cannot be placed on the calendar: an invalid request."""
    if record.reference_time.utcoffset() is None:
        raise ApiError(422, "invalid_request")


@api_router.post("/reply")
def reply_route(body: ReplyIn, request: Request) -> dict[str, Any]:
    _require_zoned_time(body.record)
    now = _now(request)
    command = interpret_reply(
        body.text,
        body.record,
        allow_confirm=allows_confirm(body.state),
        word_conf=_conf(body.word_conf),
        roster=request.app.state.roster,
    )
    command = add_alternative_checks_to_reply(
        command, body.record, body.alternatives or (), roster=request.app.state.roster
    )
    record = apply_command(body.record, command)
    return {
        "command": command.model_dump(mode="json"),
        "record": record.model_dump(mode="json"),
        "speak_text": reply_speech(command, record, today_ist(now)) or "",
        "changed": list(command.patch),
        "red": list(record.red_codes),
        "missing": list(missing_required(record)),
    }


@api_router.post("/visits", status_code=201)
def save_visit(body: VisitIn, request: Request) -> dict[str, Any]:
    missing = missing_required(body.record)
    if missing:
        raise ApiError(422, "missing_required", fields=list(missing))
    try:
        visit_id = _store(request).save_visit(
            body.record,
            confirmed_via=body.confirmed_via,
            corrections=body.corrections,
            now=_now(request),
        )
    except UnicodeEncodeError as error:
        # A string the database cannot encode (a lone surrogate) is a bad request, not a bad disk.
        raise ApiError(422, "invalid_request") from error
    except StoreError as error:
        log.exception("saving a visit failed")
        raise ApiError(503, "save_failed", msg_hi=SAVE_FAILED_HI) from error
    return {"id": visit_id, "red": list(body.record.red_codes)}


@api_router.get("/visits")
def list_visits(
    request: Request, limit: Annotated[int, Query(ge=1, le=MAX_LIST_LIMIT)] = DEFAULT_LIST_LIMIT
) -> list[dict[str, Any]]:
    try:
        return [_visit_json(v) for v in _store(request).list_visits(limit)]
    except StoreError as error:
        log.exception("listing visits failed")
        raise ApiError(503, "db_unavailable") from error


@api_router.get("/visits/{visit_id}")
def get_visit(visit_id: str, request: Request) -> dict[str, Any]:
    try:
        visit = _store(request).get_visit(visit_id)
    except StoreError as error:
        log.exception("reading a visit failed")
        raise ApiError(503, "db_unavailable") from error
    if visit is None:
        raise ApiError(404, "not_found")
    return _visit_json(visit)


@api_router.get("/selftest")
async def selftest(
    request: Request, fixture: Annotated[str, Query(pattern=r"^[a-z0-9_]{1,40}$")] = "danger_bp"
) -> dict[str, Any]:
    try:
        return await run_selftest(request.app, fixture)
    except UnknownFixture as error:
        raise ApiError(404, "unknown_fixture") from error
