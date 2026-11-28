"""Size limits: field caps on a visit, a cap on a request body, a bounded visit list.

Before these limits one request could store a transcript of any length, the page-load list then sent
every byte of it back, and a large body was read into memory whole.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
from starlette.types import Message

from app.api import (
    MAX_CORRECTIONS,
    MAX_DANGER_SIGNS,
    MAX_SYMPTOMS,
    MAX_TEXT_CHARS,
    MAX_TRANSCRIPT_CHARS,
    BoundedVisitRecord,
)
from app.config import load_settings
from app.domain.beneficiaries import load_roster
from app.domain.dates import IST
from app.domain.extract import extract
from app.domain.schema import DangerFlag, Symptom, VisitRecord
from app.main import create_app
from app.security import MAX_BODY_BYTES, BodyLimitMiddleware
from app.store import LIST_BYTE_BUDGET, Store

NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)
SITA = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
RICH = "लक्ष्मी देवी की आज एएनसी जाँच की, बीपी एक सौ पचास बटा सौ, तेज़ सिरदर्द है और धुंधला दिखता है, पीएचसी भेजा, फॉलो अप कल"
FRAMING_BYTES_PER_ROW = 1024  # the JSON keys and separators around the stored text
TOO_LARGE = {"error": {"code": "body_too_large"}}
INVALID = {"error": {"code": "invalid_request"}}
JSON_TYPE = {"content-type": "application/json"}
SYMPTOM = {"id": "fever", "negated": False, "uncertain": False, "source_quote": "बुखार"}
FLAG = {"code": "ANC_FEVER", "level": "red", "source_quote": "बुखार", "sources": ["rule"]}
CHUNK = 64 * 1024


def _bounded(**changes: Any) -> BoundedVisitRecord:
    return BoundedVisitRecord(transcript="बुखार है", reference_time=NOW, **changes)


# --- field caps on the record --------------------------------------------------------------------


def test_a_transcript_at_the_cap_is_accepted_and_one_more_character_is_refused() -> None:
    assert BoundedVisitRecord(transcript="क" * MAX_TRANSCRIPT_CHARS, reference_time=NOW)
    with pytest.raises(ValidationError):
        BoundedVisitRecord(transcript="क" * (MAX_TRANSCRIPT_CHARS + 1), reference_time=NOW)


def test_a_lone_surrogate_in_the_transcript_is_refused() -> None:
    with pytest.raises(ValidationError):
        BoundedVisitRecord(transcript="x\ud800y", reference_time=NOW)


def test_the_symptom_list_is_capped() -> None:
    symptom = Symptom(id="fever", negated=False, uncertain=False, source_quote="बुखार")
    assert _bounded(symptoms=(symptom,) * MAX_SYMPTOMS)
    with pytest.raises(ValidationError):
        _bounded(symptoms=(symptom,) * (MAX_SYMPTOMS + 1))


def test_the_danger_sign_list_is_capped() -> None:
    flag = DangerFlag(code="ANC_FEVER", level="red", source_quote="बुखार", sources=("rule",))
    assert _bounded(danger_signs=(flag,) * MAX_DANGER_SIGNS)
    with pytest.raises(ValidationError):
        _bounded(danger_signs=(flag,) * (MAX_DANGER_SIGNS + 1))


def test_the_transcript_cap_leaves_room_for_a_report_and_every_allowed_correction() -> None:
    longest_turn = MAX_TEXT_CHARS + 100  # the text, what normalising adds, and the joining newline
    assert MAX_TRANSCRIPT_CHARS >= longest_turn * (1 + MAX_CORRECTIONS)


def test_the_caps_are_far_above_a_real_visit() -> None:
    record = extract(RICH, NOW, roster=load_roster())
    assert record.symptoms and record.danger_signs
    assert len(record.transcript) * 20 < MAX_TRANSCRIPT_CHARS
    assert len(record.symptoms) * 10 < MAX_SYMPTOMS
    assert len(record.danger_signs) * 10 < MAX_DANGER_SIGNS


# --- the same caps through the API ---------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=True
    )
    with TestClient(create_app(settings)) as c:
        yield c


def _record(c: TestClient) -> dict[str, Any]:
    response = c.post("/api/extract", json={"text": SITA})
    assert response.status_code == 200, response.text
    record: dict[str, Any] = response.json()["record"]
    return record


def _post_visit(c: TestClient, record: dict[str, Any]) -> Response:
    body = {"record": record, "confirmed_via": "voice", "corrections": 0}
    content = json.dumps(body, ensure_ascii=False).encode("utf-8")
    return c.post("/api/visits", content=content, headers=JSON_TYPE)


def test_a_transcript_over_the_cap_is_a_422_and_one_at_the_cap_is_saved(client: TestClient) -> None:
    over = _post_visit(client, {**_record(client), "transcript": "क" * (MAX_TRANSCRIPT_CHARS + 1)})
    assert (over.status_code, over.json()) == (422, INVALID)
    at_cap = _post_visit(client, {**_record(client), "transcript": "क" * MAX_TRANSCRIPT_CHARS})
    assert at_cap.status_code == 201
    saved = client.get(f"/api/visits/{at_cap.json()['id']}").json()
    assert len(saved["transcript"]) == MAX_TRANSCRIPT_CHARS


def test_too_many_symptoms_or_danger_signs_are_a_422_and_the_cap_itself_is_saved(
    client: TestClient,
) -> None:
    record = _record(client)
    for name, item, cap in (
        ("symptoms", SYMPTOM, MAX_SYMPTOMS),
        ("danger_signs", FLAG, MAX_DANGER_SIGNS),
    ):
        over = _post_visit(client, {**record, name: [item] * (cap + 1)})
        assert (over.status_code, over.json()) == (422, INVALID), name
        assert _post_visit(client, {**record, name: [item] * cap}).status_code == 201, name


def test_the_reply_route_applies_the_same_cap_to_the_record_it_is_given(client: TestClient) -> None:
    record = {**_record(client), "transcript": "क" * (MAX_TRANSCRIPT_CHARS + 1)}
    body = {"text": "हाँ", "record": record, "state": "awaiting-confirm"}
    response = client.post("/api/reply", json=body)
    assert (response.status_code, response.json()) == (422, INVALID)


# --- the request body cap ------------------------------------------------------------------------


def test_a_body_over_the_limit_is_a_413_in_the_error_envelope(client: TestClient) -> None:
    response = client.post("/api/extract", content=b" " * (MAX_BODY_BYTES + 1), headers=JSON_TYPE)
    assert response.status_code == 413
    assert response.json() == TOO_LARGE
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["connection"] == "close"
    assert "content-security-policy" in response.headers


def test_a_body_exactly_at_the_limit_is_read_normally(client: TestClient) -> None:
    body = b" " * (MAX_BODY_BYTES - 2) + b"{}"
    response = client.post("/api/extract", content=body, headers=JSON_TYPE)
    assert (response.status_code, response.json()) == (422, INVALID)


def test_a_huge_visit_is_refused_and_nothing_is_stored(client: TestClient) -> None:
    body = b'{"record": {"transcript": "' + b"x" * 5_000_000 + b'"}}'
    response = client.post("/api/visits", content=body, headers=JSON_TYPE)
    assert (response.status_code, response.json()) == (413, TOO_LARGE)
    assert client.get("/api/visits").json() == []


@pytest.mark.asyncio
async def test_a_streamed_body_without_a_length_is_counted_and_refused(tmp_path: Path) -> None:
    settings = replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none")

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(MAX_BODY_BYTES // CHUNK + 2):
            yield b" " * CHUNK

    transport = httpx.ASGITransport(app=create_app(settings))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        request = c.build_request("POST", "/api/extract", content=chunks(), headers=JSON_TYPE)
        assert "content-length" not in request.headers
        response = await c.send(request)
    assert (response.status_code, response.json()) == (413, TOO_LARGE)


@pytest.mark.asyncio
async def test_a_streamed_body_under_the_limit_reaches_the_route(tmp_path: Path) -> None:
    settings = replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none")
    payload = json.dumps({"text": SITA}, ensure_ascii=False).encode("utf-8")

    async def chunks() -> AsyncIterator[bytes]:
        for start in range(0, len(payload), 16):
            yield payload[start : start + 16]

    transport = httpx.ASGITransport(app=create_app(settings))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        response = await c.post("/api/extract", content=chunks(), headers=JSON_TYPE)
    assert response.status_code == 200
    assert response.json()["record"]["transcript"]


# The guard on its own, with a hand-written inner app that answers 400 when reading the body fails
# (as the web framework does) so that the 413 has to come from the guard.


class _Sink:
    def __init__(self) -> None:
        self.sent: list[Message] = []

    async def __call__(self, message: Message) -> None:
        self.sent.append(message)

    @property
    def status(self) -> int:
        return int(self.sent[0]["status"])

    @property
    def body(self) -> bytes:
        return b"".join(m.get("body", b"") for m in self.sent if m["type"] == "http.response.body")


async def _reads_the_whole_body(scope: Any, receive: Any, send: Any) -> None:
    total = 0
    try:
        more = True
        while more:
            message = await receive()
            total += len(message.get("body", b""))
            more = message.get("more_body", False)
    except Exception:
        await send({"type": "http.response.start", "status": 400, "headers": []})
        await send({"type": "http.response.body", "body": b"parse error"})
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": str(total).encode()})


def _feed(sizes: list[int]) -> Any:
    messages: list[Message] = [
        {"type": "http.request", "body": b"x" * size, "more_body": index < len(sizes) - 1}
        for index, size in enumerate(sizes)
    ]

    async def receive() -> Message:
        return messages.pop(0)

    return receive


def _http_scope(*headers: tuple[bytes, bytes]) -> dict[str, Any]:
    return {"type": "http", "method": "POST", "path": "/api/x", "headers": list(headers)}


@pytest.mark.asyncio
async def test_a_content_length_that_understates_the_body_does_not_help_the_sender() -> None:
    sink = _Sink()
    guard = BodyLimitMiddleware(_reads_the_whole_body)
    sizes = [CHUNK] * (MAX_BODY_BYTES // CHUNK + 1)
    await guard(_http_scope((b"content-length", b"10")), _feed(sizes), sink)
    assert sink.status == 413
    assert json.loads(sink.body) == TOO_LARGE


@pytest.mark.asyncio
async def test_a_declared_length_over_the_limit_is_refused_without_reading_the_body() -> None:
    sink = _Sink()

    async def never_called_receive() -> Message:
        raise AssertionError("the body must not be read")

    declared = str(MAX_BODY_BYTES + 1).encode()
    await BodyLimitMiddleware(_reads_the_whole_body)(
        _http_scope((b"content-length", declared)), never_called_receive, sink
    )
    assert sink.status == 413


@pytest.mark.asyncio
async def test_a_body_at_the_limit_is_passed_on_whole() -> None:
    sink = _Sink()
    sizes = [CHUNK] * (MAX_BODY_BYTES // CHUNK)
    assert sum(sizes) == MAX_BODY_BYTES
    await BodyLimitMiddleware(_reads_the_whole_body)(_http_scope(), _feed(sizes), sink)
    assert sink.status == 200
    assert sink.body == str(MAX_BODY_BYTES).encode()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["websocket", "lifespan"])
async def test_the_guard_leaves_websocket_and_lifespan_scopes_alone(kind: str) -> None:
    seen: list[str] = []

    async def inner(scope: Any, receive: Any, send: Any) -> None:
        seen.append(scope["type"])

    scope = {"type": kind, "headers": [(b"content-length", str(MAX_BODY_BYTES * 10).encode())]}
    await BodyLimitMiddleware(inner)(scope, _feed([0]), _Sink())
    assert seen == [kind]


# --- the visit list is bounded -------------------------------------------------------------------


def _heavy_record(quote_chars: int) -> VisitRecord:
    quote = "क" * quote_chars
    symptom = Symptom(id="fever", negated=False, uncertain=False, source_quote=quote)
    return VisitRecord(
        transcript="क" * MAX_TRANSCRIPT_CHARS,
        reference_time=NOW,
        symptoms=(symptom,) * MAX_SYMPTOMS,
    )


def test_the_list_stops_at_its_byte_budget_and_keeps_the_newest_visits(tmp_path: Path) -> None:
    store = Store.open(tmp_path / "boldiary.db")
    try:
        ids = [
            store.save_visit(_heavy_record(1000), confirmed_via="voice", corrections=0, now=NOW)
            for _ in range(14)
        ]
        listed = store.list_visits(50)
    finally:
        store.close()
    assert 1 <= len(listed) < len(ids)
    assert [v.id for v in listed] == list(reversed(ids))[: len(listed)]


def test_a_row_larger_than_the_whole_budget_is_still_listed(tmp_path: Path) -> None:
    store = Store.open(tmp_path / "boldiary.db")
    try:
        # Such a row can only exist from before the caps: model_copy skips the validation.
        giant = _bounded().model_copy(update={"transcript": "क" * (LIST_BYTE_BUDGET // 3 + 1)})
        visit_id = store.save_visit(giant, confirmed_via="voice", corrections=0, now=NOW)
        assert [v.id for v in store.list_visits()] == [visit_id]
    finally:
        store.close()


def test_the_page_load_list_stays_under_the_budget_even_for_maximal_visits(
    client: TestClient,
) -> None:
    base = _record(client)
    heavy = {
        **base,
        "transcript": "क" * MAX_TRANSCRIPT_CHARS,
        "symptoms": [{**SYMPTOM, "source_quote": "क" * 1000}] * MAX_SYMPTOMS,
    }
    for _ in range(14):
        assert _post_visit(client, heavy).status_code == 201
    response = client.get("/api/visits")
    assert response.status_code == 200
    rows = response.json()
    assert 1 <= len(rows) < 14
    assert len(response.content) <= LIST_BYTE_BUDGET + FRAMING_BYTES_PER_ROW * len(rows)


def test_the_usual_list_is_not_trimmed(client: TestClient) -> None:
    for _ in range(5):
        assert _post_visit(client, _record(client)).status_code == 201
    assert len(client.get("/api/visits").json()) == 5
