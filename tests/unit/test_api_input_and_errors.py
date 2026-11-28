"""API input validation and error shape: blank text is refused, and every /api/ error is an envelope."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app.api as api_module
from app.config import load_settings
from app.main import create_app

SITA = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
INVALID = {"error": {"code": "invalid_request"}}
BLANK_TEXTS = [
    pytest.param(" ", id="one-space"),
    pytest.param("        ", id="spaces"),
    pytest.param("\n", id="newline"),
    pytest.param("\n\n\n", id="newlines"),
    pytest.param("\t", id="tab"),
    pytest.param(" \t\r\n ", id="mixed"),
    pytest.param("\u00a0", id="no-break-space"),
]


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


@pytest.mark.parametrize("text", BLANK_TEXTS)
def test_extract_refuses_blank_text(client: TestClient, text: str) -> None:
    response = client.post("/api/extract", json={"text": text})
    assert response.status_code == 422
    assert response.json() == INVALID


@pytest.mark.parametrize("text", BLANK_TEXTS)
def test_reply_refuses_blank_text(client: TestClient, text: str) -> None:
    body = {"text": text, "record": _record(client), "state": "awaiting-confirm"}
    response = client.post("/api/reply", json=body)
    assert response.status_code == 422
    assert response.json() == INVALID


def test_the_refusal_never_echoes_the_input(client: TestClient) -> None:
    response = client.post("/api/extract", json={"text": " \n\t "})
    assert response.text == '{"error":{"code":"invalid_request"}}'


@pytest.mark.parametrize("text", [SITA, f"   {SITA}   ", f"\n{SITA}\n"])
def test_extract_still_accepts_ordinary_and_padded_text(client: TestClient, text: str) -> None:
    response = client.post("/api/extract", json={"text": text})
    assert response.status_code == 200, response.text
    assert response.json()["record"]["bp"]["value"] == {"sys": 120, "dia": 80}


def test_reply_still_accepts_padded_text(client: TestClient) -> None:
    body = {"text": "  हाँ सही है  ", "record": _record(client), "state": "awaiting-confirm"}
    assert client.post("/api/reply", json=body).status_code == 200


def test_the_text_passed_on_is_not_stripped(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    real_extract = api_module.extract

    def spy(text: str, *args: Any, **kwargs: Any) -> Any:
        seen.append(text)
        return real_extract(text, *args, **kwargs)

    monkeypatch.setattr(api_module, "extract", spy)
    padded = f"  {SITA}\n"
    assert client.post("/api/extract", json={"text": padded}).status_code == 200
    assert seen == [padded]


def test_the_length_cap_still_applies_next_to_the_blank_check(client: TestClient) -> None:
    at_cap = " " * 1999 + "x"
    over_cap = " " * 2000 + "x"
    assert client.post("/api/extract", json={"text": at_cap}).status_code == 200
    response = client.post("/api/extract", json={"text": over_cap})
    assert response.status_code == 422
    assert response.json() == INVALID


def test_wrong_method_on_an_api_route_is_an_envelope_with_allow(client: TestClient) -> None:
    response = client.get("/api/extract")
    assert response.status_code == 405
    assert response.json() == {"error": {"code": "method_not_allowed"}}
    assert response.headers["allow"] == "POST"
    assert response.headers["cache-control"] == "no-store"


def test_wrong_method_on_the_status_route_lists_both_allowed_methods(client: TestClient) -> None:
    response = client.post("/api/status")
    assert response.status_code == 405
    assert response.json() == {"error": {"code": "method_not_allowed"}}
    assert {m.strip() for m in response.headers["allow"].split(",")} == {"GET", "HEAD"}


def test_unknown_api_path_is_a_not_found_envelope(client: TestClient) -> None:
    response = client.get("/api/nothing")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found"}}
    assert response.headers["cache-control"] == "no-store"


def test_other_http_errors_under_api_use_a_generic_code_without_the_detail(
    client: TestClient,
) -> None:
    def teapot() -> None:
        raise HTTPException(status_code=418, detail="a private detail", headers={"X-Probe": "1"})

    client.app.add_api_route("/api/teapot", teapot, methods=["GET"])
    response = client.get("/api/teapot")
    assert response.status_code == 418
    assert response.json() == {"error": {"code": "http_error"}}
    assert response.headers["x-probe"] == "1"
    assert "private" not in response.text


def test_existing_api_errors_are_unchanged(client: TestClient) -> None:
    missing = client.get("/api/visits/v_missing")
    assert (missing.status_code, missing.json()) == (404, {"error": {"code": "not_found"}})
    response = client.post("/api/extract", json={})
    assert (response.status_code, response.json()) == (422, INVALID)


def test_a_missing_static_file_keeps_its_current_body(client: TestClient) -> None:
    response = client.get("/static/nothing-here.css")
    assert response.status_code == 404
    assert response.content == b'{"detail":"Not Found"}'


def test_unknown_path_outside_api_keeps_its_current_body(client: TestClient) -> None:
    response = client.get("/nothing-here")
    assert response.status_code == 404
    assert response.content == b'{"detail":"Not Found"}'


def test_wrong_method_outside_api_keeps_its_current_body(client: TestClient) -> None:
    response = client.post("/tts/nothing.wav")
    assert response.status_code == 405
    assert response.content == b'{"detail":"Method Not Allowed"}'
    assert response.headers["allow"] == "GET"
    assert "cache-control" not in response.headers
