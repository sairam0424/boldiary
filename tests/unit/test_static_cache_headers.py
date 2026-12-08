"""Static files are revalidated on every use, and a font is served as a font.

A rebuilt image used to be able to load a mix of old and new files: the browser kept its own copy of
`app.js` for a while after the server had a newer one. Only `/static` is changed here; the API
keeps `no-store` and every other route keeps its own headers.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import starlette.responses
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
FONT = "/static/fonts/NotoSansDevanagari-Regular.woff2"
FILES = [
    "/static/app.js",
    "/static/theme-init.js",
    "/static/modules/ui.js",
    "/static/modules/theme.js",
    "/static/styles.css",
    "/static/judge.css",
    "/static/i18n/hi.json",
    "/static/favicon.svg",
    FONT,
]


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none")
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.mark.parametrize("path", FILES)
def test_a_static_file_must_be_revalidated_and_keeps_its_validators(
    client: TestClient, path: str
) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["etag"]
    assert response.headers["last-modified"]


def test_an_unchanged_static_file_is_a_304_that_still_says_no_cache(client: TestClient) -> None:
    first = client.get("/static/app.js")
    again = client.get("/static/app.js", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"
    assert again.content == b""


def test_a_missing_static_file_is_still_a_plain_404(client: TestClient) -> None:
    response = client.get("/static/nothing-here.js")
    assert response.status_code == 404
    assert response.content == b'{"detail":"Not Found"}'


def test_the_font_is_served_as_a_font_even_where_the_system_does_not_know_woff2(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_guess: Any = starlette.responses.guess_type

    def slim_image_guess(path: Any, strict: bool = True) -> Any:
        # The image's type table has no woff2, so the framework alone says octet-stream.
        return (None, None) if str(path).endswith(".woff2") else real_guess(path, strict)

    monkeypatch.setattr(starlette.responses, "guess_type", slim_image_guess)
    response = client.get(FONT)
    assert response.status_code == 200
    assert response.headers["content-type"] == "font/woff2"
    assert (
        len(response.content)
        == (STATIC / "fonts" / "NotoSansDevanagari-Regular.woff2").stat().st_size
    )


def test_other_static_types_are_not_changed(client: TestClient) -> None:
    assert client.get("/static/app.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/static/i18n/hi.json").headers["content-type"].startswith("application/json")
    assert client.get("/static/styles.css").headers["content-type"].startswith("text/css")


def test_the_api_and_the_probes_keep_their_own_cache_headers(client: TestClient) -> None:
    assert client.get("/api/status").headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/healthz").headers
    assert "cache-control" not in client.get("/readyz").headers
