from dataclasses import replace

from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app
from app.security import CSP, SECURITY_HEADERS


def _client(tmp_path):
    return TestClient(create_app(replace(load_settings({}), model_dir=tmp_path / "none")))


def test_security_headers_are_on_the_main_screen(tmp_path):
    r = _client(tmp_path).get("/")
    assert r.headers["content-security-policy"] == CSP
    assert set(SECURITY_HEADERS) == {
        "X-Content-Type-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "Cross-Origin-Opener-Policy",
    }
    for name, value in SECURITY_HEADERS.items():
        assert r.headers[name] == value
    assert r.headers["permissions-policy"] == "microphone=(self), camera=(), geolocation=()"
    assert "frame-ancestors 'none'" in CSP
    assert "default-src 'self'" in CSP


def test_only_api_responses_are_not_cached(tmp_path):
    client = _client(tmp_path)
    api = client.get("/api/x")
    assert api.status_code == 404
    assert api.headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/").headers
