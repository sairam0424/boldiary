"""The judge layer's second style sheet, `app/static/judge.css` (lane R7).

`styles.css` has no room left (56,927 of 57,344 bytes when R7 ran, 57,279 after R8-1) and its light block must stay byte-identical, so the
judge and panel layer lives in a second file that loads after it. It uses the tokens of `styles.css` and
nothing else: no colour literal, no new custom property, no `!important`, no `url(`. Dark therefore comes for
free, and the layer can be removed by deleting one link tag.

This file pins the file itself: its size, what it may contain, where the page links it and how the server
hands it out. The rules of each feature (the step strip, the try-it tile) are pinned further down.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app
from tests.helpers.judge_sheet import (
    JUDGE_CSS,
    STYLES_CSS,
    declarations,
    judge_rules,
    judge_text,
    root_tokens,
    strip_comments,
)
from tests.helpers.page_markup import parse_page

JUDGE_BYTES_MAX = 6_144  # the end of tier P1 (3,072 at the end of P0); a later overrun cuts the last item and never raises this again
JUDGE_BYTES_CEILING = 6_144  # the end of tier P1: no tier may pass it
STYLES_BYTES_AT_R7_START = 57_279  # 56_927 at R7 start (D1); +352 for R8-1
LINK_ORDER = ["/static/theme-init.js", "/static/styles.css", "/static/judge.css"]

COLOUR_VALUE = re.compile(
    r"#[0-9A-Fa-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\("
    r"|\b(?:white|black|red|green|blue|yellow|orange|purple|gray|grey|silver|navy|teal|maroon)\b"
)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none")
    with TestClient(create_app(settings)) as c:
        yield c


# ---- (a) the size ----


def test_the_judge_sheet_exists_and_is_within_its_budget() -> None:
    size = JUDGE_CSS.stat().st_size
    assert size > 0
    assert size <= JUDGE_BYTES_MAX, (
        f"judge.css is {size} bytes, the tier's limit is {JUDGE_BYTES_MAX}"
    )
    assert JUDGE_BYTES_MAX <= JUDGE_BYTES_CEILING


def test_styles_css_did_not_change_in_this_lane() -> None:
    size = STYLES_CSS.stat().st_size
    assert size == STYLES_BYTES_AT_R7_START, (
        f"styles.css is {size} bytes, the pinned size is {STYLES_BYTES_AT_R7_START} (56,927 when "
        "lane R7 started, raised by R8-1): the judge layer never edits it (D1); a later change "
        "to styles.css raises this pin on purpose"
    )


def test_the_judge_sheet_starts_with_a_comment_that_says_what_it_is() -> None:
    text = judge_text().lstrip()
    assert text.startswith("/*"), "a header comment comes first"
    assert "styles.css" in text.split("*/", 1)[0], "it says that it loads after styles.css"


# ---- (b) to (e) what it may hold ----


def test_no_colour_literal_stands_anywhere_in_the_judge_sheet() -> None:
    body = strip_comments(judge_text())
    for _, selectors, rule in judge_rules():
        for name, value in rule.items():
            assert not COLOUR_VALUE.search(value), f"{selectors}: {name}: {value}"
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\s*[;}]", body), "a hex colour"


def test_every_variable_it_uses_is_a_token_of_styles_css_and_it_declares_none() -> None:
    tokens = root_tokens()
    assert "--ok" in tokens and "--fg" in tokens, "the :root reader works"
    body = strip_comments(judge_text())
    used = set(re.findall(r"var\(\s*(--[\w-]+)", body))
    missing = used - tokens
    assert not missing, f"not defined in :root of styles.css: {sorted(missing)}"
    for _, selectors, rule in judge_rules():
        declared_here = [name for name in rule if name.startswith("--")]
        assert not declared_here, f"{selectors} declares a custom property {declared_here}"


def test_it_has_no_important_import_url_or_address() -> None:
    body = strip_comments(judge_text())
    assert "!important" not in body.lower()
    assert "@import" not in body.lower()
    assert "url(" not in body.lower()
    assert "http" not in judge_text().lower()
    assert "//" not in body


def test_it_never_asks_the_system_which_colour_scheme_it_prefers() -> None:
    assert "prefers-color-scheme" not in judge_text()
    assert "color-scheme" not in strip_comments(judge_text()), "the theme is styles.css's"


def test_it_is_plain_css_with_balanced_braces() -> None:
    body = strip_comments(judge_text())
    assert body.count("{") == body.count("}")
    assert declarations("a: 1; b: 2") == {"a": "1", "b": "2"}
    assert all(selectors and all(selectors) for _, selectors, _ in judge_rules())


# ---- (f) where the page links it ----


def test_the_head_loads_the_theme_script_then_styles_css_then_judge_css() -> None:
    page = parse_page()
    head = next(e for e in page.elements if e.tag == "head")
    sources = [
        child.attrs.get("src") or child.attrs.get("href")
        for child in head.children
        if (child.tag == "script" and child.attrs.get("src") == "/static/theme-init.js")
        or (child.tag == "link" and child.attrs.get("rel") == "stylesheet")
    ]
    assert sources == LINK_ORDER, sources
    app = [
        i
        for i, child in enumerate(head.children)
        if child.tag == "script" and child.attrs.get("src") == "/static/app.js"
    ]
    judge = [
        i for i, child in enumerate(head.children) if child.attrs.get("href") == "/static/judge.css"
    ]
    assert app and judge and judge[0] < app[0], "the sheet is linked before the app script"


def test_the_judge_link_is_a_plain_stylesheet_link() -> None:
    page = parse_page()
    link = next(e for e in page.elements if e.attrs.get("href") == "/static/judge.css")
    assert link.tag == "link" and link.attrs == {"rel": "stylesheet", "href": "/static/judge.css"}


# ---- (g) how the server hands it out ----


def test_judge_css_is_served_with_the_headers_of_styles_css(client: TestClient) -> None:
    styles = client.get("/static/styles.css")
    judge = client.get("/static/judge.css")
    assert judge.status_code == 200
    assert judge.headers["content-type"] == styles.headers["content-type"]
    assert judge.headers["content-type"].startswith("text/css")
    assert judge.headers["cache-control"] == styles.headers["cache-control"] == "no-cache"
    assert judge.headers["etag"] and judge.headers["last-modified"]
    assert judge.content == JUDGE_CSS.read_bytes()


def test_an_unchanged_judge_css_is_a_304_that_still_says_no_cache(client: TestClient) -> None:
    first = client.get("/static/judge.css")
    again = client.get("/static/judge.css", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"


def test_the_policy_still_allows_only_our_own_styles(client: TestClient) -> None:
    policy = client.get("/").headers["content-security-policy"]
    assert "style-src 'self'" in policy and "unsafe-inline" not in policy
