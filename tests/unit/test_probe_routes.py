"""Probe routes: HEAD answers like GET on the four probe routes, and /healthz names the database."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app

PROBE_ROUTES = ("/", "/healthz", "/readyz", "/api/status")


def _settings(data_dir: Path, model_dir: Path):
    return replace(
        load_settings({}), data_dir=data_dir, model_dir=model_dir / "none", seed_demo=True
    )


@pytest.fixture
def app(tmp_path: Path):
    return create_app(_settings(tmp_path, tmp_path))


def _same_answer(client: TestClient, path: str) -> None:
    got = client.get(path)
    head = client.head(path)
    assert head.status_code == got.status_code, path
    assert dict(head.headers) == dict(got.headers), path
    assert head.content == b"", path


@pytest.mark.parametrize("path", PROBE_ROUTES)
def test_head_answers_exactly_as_get(app, path: str) -> None:
    _same_answer(TestClient(app), path)


def test_head_main_screen_is_200_html(app) -> None:
    head = TestClient(app).head("/")
    assert head.status_code == 200
    assert head.headers["content-type"].startswith("text/html")
    assert head.content == b""


def test_head_healthz_is_200(app) -> None:
    assert TestClient(app).head("/healthz").status_code == 200


def test_head_readyz_has_the_status_of_get_when_not_ready_and_when_ready(app) -> None:
    client = TestClient(app)
    app.state.readiness.register("stt", required=True)
    assert client.get("/readyz").status_code == 503
    assert client.head("/readyz").status_code == 503
    app.state.readiness.set_state("stt", "ready")
    assert client.get("/readyz").status_code == 200
    assert client.head("/readyz").status_code == 200
    _same_answer(client, "/readyz")


def test_head_api_status_has_the_status_of_get(app) -> None:
    client = TestClient(app)
    assert client.get("/api/status").status_code == 200
    assert client.head("/api/status").status_code == 200


@pytest.mark.parametrize("path", ["/api/extract", "/api/reply"])
def test_head_is_still_refused_on_a_post_only_route(app, path: str) -> None:
    head = TestClient(app).head(path)
    assert head.status_code == 405
    assert "head" not in head.headers["allow"].lower()


@pytest.mark.parametrize(
    "path", ["/api/beneficiaries", "/api/visits", "/api/selftest", "/tts/nothing.wav"]
)
def test_head_is_not_added_to_any_other_route(app, path: str) -> None:
    head = TestClient(app).head(path)
    assert head.status_code == 405
    assert "head" not in head.headers["allow"].lower()


def _healthz(client: TestClient) -> dict[str, Any]:
    response = client.get("/healthz")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def test_healthz_says_the_database_is_ready_when_the_store_opened(app) -> None:
    with TestClient(app) as client:
        body = _healthz(client)
        assert body["db"] == "ready"
        assert body["db"] == app.state.readiness.snapshot()["db"]


def test_healthz_says_the_database_is_unavailable_when_the_store_could_not_open(
    tmp_path: Path,
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("not a folder")
    with TestClient(create_app(_settings(blocker / "below", tmp_path))) as client:
        body = _healthz(client)
        assert body["db"] == "unavailable"
        assert body["db"] == client.app.state.readiness.snapshot()["db"]
        assert client.get("/readyz").json()["components"]["db"] == "unavailable"
        assert body["status"] == "ok"


def test_healthz_db_falls_back_to_unavailable_before_the_component_is_registered(app) -> None:
    assert app.state.readiness.snapshot() == {}
    assert _healthz(TestClient(app))["db"] == "unavailable"
