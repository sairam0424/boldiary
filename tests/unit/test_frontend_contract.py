"""The browser's view of the server: every route the page calls exists with the method it uses."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from app.main import app

API_JS = Path(__file__).resolve().parents[2] / "app" / "static" / "modules" / "api.js"

REST_ROUTES = (
    ("GET", "/api/status"),
    ("GET", "/api/beneficiaries"),
    ("POST", "/api/extract"),
    ("POST", "/api/reply"),
    ("POST", "/api/visits"),
    ("GET", "/api/visits"),
    ("POST", "/api/tts"),
    ("GET", "/tts/{}.wav"),
    ("GET", "/api/fixtures"),
    ("GET", "/fixtures/audio/{}.wav"),
)


def _normal(path: str) -> str:
    return re.sub(r"\{[^}]*\}", "{}", path)


def _collect(routes: Iterable[Any], prefix: str, found: set[tuple[str, str]]) -> None:
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:  # an included router: FastAPI keeps it as one wrapper route
            _collect(inner.routes, prefix + route.include_context.prefix, found)
            continue
        path = _normal(prefix + getattr(route, "path", ""))
        methods = getattr(route, "methods", None)
        if methods:
            found.update((method, path) for method in methods)
        elif "WebSocket" in type(route).__name__:
            found.add(("WS", path))


def _routes() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    _collect(app.routes, "", found)
    return found


def test_rest_contract_routes_exist():
    routes = _routes()
    missing = [item for item in REST_ROUTES if item not in routes]
    assert not missing, missing


def test_ws_stt_route_exists():
    assert ("WS", "/ws/stt") in _routes()


def test_api_js_endpoints_match_routes():
    source = API_JS.read_text(encoding="utf-8")
    block = re.search(r"ENDPOINTS\s*=\s*Object\.freeze\(\{(.*?)\}\)", source, re.DOTALL)
    assert block, "ENDPOINTS not found in api.js"
    values = re.findall(r":\s*\"(/[^\"]+)\"", block[1])
    assert len(values) == 8
    paths = {path for _, path in _routes()}
    for value in values:
        assert _normal(value) in paths, value
