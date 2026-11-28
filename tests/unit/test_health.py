from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.health import ReadinessRegistry, SessionCounter, current_rss_mb
from app.main import create_app


def test_readiness_needs_every_required_component_ready():
    reg = ReadinessRegistry()
    assert reg.is_ready() is True  # nothing registered
    reg.register("stt", required=True)
    reg.register("tts", required=False)
    assert reg.snapshot() == {"stt": "loading", "tts": "loading"}
    assert reg.is_ready() is False
    reg.set_state("stt", "ready")
    assert reg.is_ready() is True
    reg.set_state("stt", "unavailable")
    assert reg.is_ready() is False
    reg.set_state("stt", "degraded")
    assert reg.is_ready() is True


def test_snapshot_is_a_copy():
    reg = ReadinessRegistry()
    reg.register("db", required=True)
    first = reg.snapshot()
    first["db"] = "ready"
    first["extra"] = "ready"
    assert reg.snapshot() == {"db": "loading"}


def test_unknown_component_raises_key_error():
    with pytest.raises(KeyError):
        ReadinessRegistry().set_state("nope", "ready")


def test_session_counter_respects_the_limit():
    counter = SessionCounter()
    assert counter.try_acquire(2) is True
    assert counter.try_acquire(2) is True
    assert counter.try_acquire(2) is False
    assert counter.count == 2
    counter.release()
    assert counter.count == 1


def test_session_counter_cannot_go_below_zero():
    counter = SessionCounter()
    with pytest.raises(ValueError):
        counter.release()


def test_rss_is_plausible():
    assert 10 < current_rss_mb() < 4096


@pytest.fixture
def app(tmp_path):
    return create_app(replace(load_settings({}), model_dir=tmp_path / "none"))


def test_healthz_is_up_while_the_process_is_up(app):
    r = TestClient(app).get("/healthz")
    assert r.status_code == 200
    j = r.json()
    assert {"status", "version", "stt", "tts", "active_sessions", "rss_mb"} <= set(j)
    assert j["status"] == "ok"
    assert j["active_sessions"] == 0
    assert j["stt"] in {"unavailable", "loading"}


def test_readyz_follows_the_required_components(app):
    client = TestClient(app)
    app.state.readiness.register("stt", required=True)
    r = client.get("/readyz")
    assert r.status_code == 503
    assert r.json()["ready"] is False
    app.state.readiness.set_state("stt", "ready")
    r = client.get("/readyz")
    assert r.status_code == 200
    assert r.json() == {"ready": True, "components": {"stt": "ready"}}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_documentation_routes_are_off(app, path):
    assert TestClient(app).get(path).status_code == 404
