"""The head of the page loads the theme script first, under the strict policy (lane R6).

`theme-init.js` is a classic script with a `src`: it runs before the style sheet is read, so a worker who chose
dark never sees a flash of light. It is not inline (the policy allows only `'self'` scripts and styles) and the
server hands it out like every other static file.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app
from tests.helpers.page_markup import parse_page

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
THEME_FILES = ["/static/theme-init.js", "/static/modules/theme.js"]


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none")
    with TestClient(create_app(settings)) as c:
        yield c


def _head_children() -> list[tuple[str, dict[str, str | None]]]:
    page = parse_page()
    head = next(e for e in page.elements if e.tag == "head")
    return [(child.tag, child.attrs) for child in head.children]


def test_the_theme_script_is_in_the_head_before_the_style_sheet() -> None:
    head = _head_children()
    scripts = [
        i
        for i, (tag, attrs) in enumerate(head)
        if tag == "script" and attrs.get("src") == "/static/theme-init.js"
    ]
    sheets = [
        i
        for i, (tag, attrs) in enumerate(head)
        if tag == "link" and attrs.get("rel") == "stylesheet"
    ]
    assert len(scripts) == 1, "the theme script is in the head once"
    assert [head[i][1].get("href") for i in sheets] == [
        "/static/styles.css",
        "/static/judge.css",
    ], "the two sheets, the judge layer (lane R7) after the main one"
    assert scripts[0] < sheets[0], "it runs before the first style sheet, so there is no flash"


def test_the_theme_script_is_a_plain_blocking_classic_script() -> None:
    attrs = next(
        a
        for tag, a in _head_children()
        if tag == "script" and a.get("src") == "/static/theme-init.js"
    )
    assert set(attrs) == {"src"}, f"no type, defer, async or module: {sorted(attrs)}"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<script src="/static/theme-init.js"></script>' in html, (
        "and nothing is written between the tags"
    )


def test_every_script_of_the_page_has_a_source() -> None:
    scripts = [a for tag, a in _head_children() if tag == "script"]
    assert [a.get("src") for a in scripts] == ["/static/theme-init.js", "/static/app.js"]


def test_the_policy_allows_the_script_because_it_is_ours_and_not_because_it_is_inline(
    client: TestClient,
) -> None:
    policy = client.get("/").headers["content-security-policy"]
    assert "script-src 'self'" in policy and "style-src 'self'" in policy
    assert "unsafe-inline" not in policy and "nonce" not in policy and "sha" not in policy


@pytest.mark.parametrize("path", THEME_FILES)
def test_the_theme_files_are_served_and_revalidated(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["etag"]
    assert response.headers["last-modified"]
