import re
from dataclasses import replace
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app

IDS = (
    "mic-button",
    "stop-button",
    "sample-button",
    "confirm-button",
    "correct-button",
    "engine-status",
    "status",
    "household-list",
    "saved-list",
    "transcript",
    "danger-banner",
    "error-banner",
    "readback-text",
    "readback-play",
)
START_HIDDEN = (
    "stop-button",
    "confirm-button",
    "correct-button",
    "readback-play",
    "danger-banner",
    "error-banner",
)
START_DISABLED = ("mic-button", "sample-button")

# (Hindi label, English gloss) pairs from the markup contract.
GLOSSED = (
    ("बोलकर बताइए", "Tell the visit by speaking"),
    ("नमूना आवाज़ चलाइए", "Play a sample voice"),
    ("रोकिए", "Stop"),
    ("सही है, सेव कीजिए", "Correct, save"),
    ("एक बात बदलिए", "Change one thing"),
    ("सुनिए", "Listen"),
    ("ख़तरे का संकेत! ANM या PHC को तुरंत बताइए", "Danger sign! Tell ANM or PHC at once"),
    ("आज के घर", "Households to visit today"),
    ("सेव किए गए रिकॉर्ड", "Saved records"),
)
HINDI_ONLY = (
    "इंटरनेट के बिना चल रहा है",
    "तैयार हो रहे हैं, कृपया रुकिए…",
    "यह प्रोटोटाइप है, मरीज़ की देखभाल के लिए नहीं",
)
READY_TEXT = "सब कुछ तैयार है"
URL = re.compile(r"https?://[^\s\"'<>)]+")
W3 = "http://www.w3.org/"


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def _parse(html: str) -> list[tuple[str, dict[str, str | None]]]:
    parser = _Tags()
    parser.feed(html)
    return parser.tags


def _by_id(html: str) -> dict[str, dict[str, str | None]]:
    return {a["id"]: a for _, a in _parse(html) if a.get("id")}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(replace(load_settings({}), model_dir=tmp_path / "none")))


def test_main_screen_is_real_markup_without_inline_code(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    html = r.text
    assert 'data-boldiary="main"' in html
    assert "<title>BolDiary" in html
    assert 'lang="hi"' in html
    assert len(r.content) > 2048
    assert "style=" not in html
    assert "<style" not in html.lower()
    scripts = [a for t, a in _parse(html) if t == "script"]
    assert scripts and all(a.get("src") for a in scripts)
    assert all(u.startswith(W3) for u in URL.findall(html))


def test_every_local_reference_is_served_and_has_no_external_url(client):
    html = client.get("/").text
    refs = [a.get("src") or a.get("href") for _, a in _parse(html) if a.get("src") or a.get("href")]
    local = [ref for ref in refs if ref and ref.startswith("/")]
    assert {
        "/static/theme-init.js",
        "/static/styles.css",
        "/static/judge.css",
        "/static/app.js",
        "/static/favicon.svg",
    } <= set(local)
    assert all(ref and not ref.startswith(("http:", "https:", "//")) for ref in refs)
    for ref in local:
        r = client.get(ref)
        assert r.status_code == 200, ref
        assert all(u.startswith(W3) for u in URL.findall(r.text)), ref


def test_the_fourteen_ids_carry_equal_test_ids(client):
    by_id = _by_id(client.get("/").text)
    for name in IDS:
        assert name in by_id, name
        assert by_id[name].get("data-testid") == name
    ids = [a["id"] for _, a in _parse(client.get("/").text) if a.get("id")]
    assert len(ids) == len(set(ids))


def test_initial_states(client):
    by_id = _by_id(client.get("/").text)
    assert by_id["status"].get("data-state") == "booting"
    for name in START_HIDDEN:
        assert "hidden" in by_id[name], name
    for name in START_DISABLED:
        assert "disabled" in by_id[name], name
        assert "hidden" not in by_id[name], name


def test_every_text_of_the_markup_contract_is_present(client):
    html = client.get("/").text
    glosses = re.findall(r'<small class="gloss" lang="en">([^<]*)</small>', html)
    for hindi, english in GLOSSED:
        assert hindi in html, hindi
        assert english in glosses, english
    for text in HINDI_ONLY:
        assert text in html, text
    assert READY_TEXT in client.get("/static/app.js").text
