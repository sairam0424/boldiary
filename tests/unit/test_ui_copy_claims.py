"""The claims policy for the words the page itself shows.

`test_claims_policy.py` scans the README, the deck, docs/EVAL.md and the video scripts. Nothing scanned
the page: every Hindi string and English gloss in `app/static/i18n/hi.json`, and the text and the
accessible names written in `app/static/index.html`. Those words are what a judge and an ASHA worker
read, so they follow the same rules (no diagnosis, screening, triage, monitoring or alert wording, no
"not a medical device", no bare percentage). The rules are the ones of the other module, imported, not
copied; the one addition is English "warning", because the Hindi word for it is already a rule there
and the page puts an English gloss under its Hindi.

What is scanned is text a person reads: the text of the elements, and the attributes that become a
spoken or shown name (`aria-label`, `title`, `alt`, `placeholder`). Markup such as `role="alert"`, which
the page needs for assistive technology and which nobody reads as a claim, is not text.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.unit.test_claims_policy import RULES, violations

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
DICTIONARY = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
NAME_ATTRIBUTES = ("aria-label", "title", "alt", "placeholder")
NOT_TEXT_TAGS = {"script", "style"}
# The one rule this page adds to the shared ones.
WARNING = ("warning", re.compile(r"\bwarn\w*", re.IGNORECASE))


class _PageText(HTMLParser):
    """The text pieces of a page, in order: element text first-come, and the accessible names."""

    def __init__(self) -> None:
        super().__init__()
        self.pieces: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in NOT_TEXT_TAGS:
            self._skip += 1
        for name, value in attrs:
            if name in NAME_ATTRIBUTES and value and value.strip():
                self.pieces.append(value.strip())

    def handle_endtag(self, tag):
        if tag in NOT_TEXT_TAGS and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.pieces.append(" ".join(data.split()))


def page_text(html: str) -> list[str]:
    parser = _PageText()
    parser.feed(html)
    return parser.pieces


def ui_violations(text: str) -> list[tuple[str, str]]:
    """The shared rules, then the one this page adds."""
    found = violations(text)
    name, pattern = WARNING
    found += [(name, m.group(0)) for m in pattern.finditer(text)]
    return found


# ---- the page's own words ----


@pytest.mark.parametrize("key", sorted(DICTIONARY))
def test_every_hindi_string_and_gloss_in_the_dictionary_passes_the_policy(key: str) -> None:
    assert ui_violations(DICTIONARY[key]) == [], key


def test_the_text_and_the_accessible_names_in_index_html_pass_the_policy() -> None:
    found = {piece: ui_violations(piece) for piece in page_text(INDEX)}
    assert {piece: hits for piece, hits in found.items() if hits} == {}


def test_the_scan_is_not_empty() -> None:
    """A parser that read nothing would pass every rule."""
    pieces = page_text(INDEX)
    assert len(DICTIONARY) >= 100
    assert len(pieces) >= 40
    assert any("BolDiary" in piece for piece in pieces)
    assert "Danger sign! Tell ANM or PHC at once" in pieces
    assert any(piece.startswith("ख़तरे का संकेत! ANM या PHC") for piece in pieces)


def test_every_shared_rule_is_applied_to_the_page_text() -> None:
    assert len(RULES) >= 15
    assert violations("It never diagnoses.") == []  # the shared allow-list, not a new one
    assert [name for name, _ in ui_violations("It will diagnose anaemia.")] == ["diagnose"]


# ---- the scan itself, with a bad and a good example for each way a claim can reach the page ----

BAD_HTML = (
    ("diagnose", "<p>The app diagnoses anaemia.</p>"),
    ("screen", "<button>Helps screen women for anaemia</button>"),
    ("triage", "<h2>Triage list</h2>"),
    ("monitor", "<p>It monitors the mother.</p>"),
    ("alert", "<p>An alert follows.</p>"),
    ("medical device", "<p>This is not a medical device.</p>"),
    ("hindi alert", "<p>अलर्ट</p>"),
    ("hindi alert", "<p>चेतावनी</p>"),
    ("hindi diagnose", "<p>निदान</p>"),
    ("hindi screening", "<p>स्क्रीनिंग</p>"),
    ("warning", "<p>Warning: tell the ANM.</p>"),
    ("alert", '<div aria-label="Danger alert"></div>'),
    ("warning", '<input placeholder="warning">'),
    ("diagnose", '<img alt="diagnosis chart">'),
    ("monitor", '<a title="monitoring">x</a>'),
    ("percentage", "<p>Recall is 95%.</p>"),
)
GOOD_HTML = (
    '<div role="alert" aria-live="polite" data-testid="error-banner" hidden></div>',
    '<output role="status"></output>',
    "<p>Danger sign! Tell ANM or PHC at once</p>",
    "<p>This is a prototype. It never diagnoses.</p>",
    '<script>const alert = "alert";</script><style>#a::after { content: "alert" }</style>',
    '<button aria-label="Listen to the read-back">Listen</button>',
)


@pytest.mark.parametrize(("rule", "html"), BAD_HTML)
def test_a_claim_in_the_text_or_in_an_accessible_name_is_caught(rule: str, html: str) -> None:
    hits = {name for piece in page_text(html) for name, _ in ui_violations(piece)}
    assert rule in hits, (rule, page_text(html))


@pytest.mark.parametrize("html", GOOD_HTML)
def test_roles_scripts_styles_and_ordinary_words_are_not_claims(html: str) -> None:
    assert [hit for piece in page_text(html) for hit in ui_violations(piece)] == []
