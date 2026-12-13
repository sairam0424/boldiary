"""English words inside Hindi text are marked lang="en" in the page's own markup.

A screen reader reads a Hindi element in the Hindi voice. "ANM" and "PHC" in "ANM या PHC को तुरंत
बताइए" would come out as Hindi letters, so each Latin run is wrapped in `<span lang="en">`. The check
reads index.html, finds every element that carries `data-i18n`, and wants every Latin word in its text
to sit under an element whose language is English. `{n}`-style placeholders are filled with numbers
later and are not words. Text that JavaScript writes (the banner for another level, a fault notice) is
marked by `langRuns()` and tested in tests/js/lang-runs.test.mjs.
"""

import json
import re
from html.parser import HTMLParser

from tests.helpers.page_markup import STATIC, VOID_TAGS, index_html

LATIN_WORD = re.compile(r"[A-Za-z]+")
PLACEHOLDER = re.compile(r"\{[a-z_]+\}")
DEVANAGARI = re.compile(r"[ऀ-ॿ]")


class _LatinInI18nText(HTMLParser):
    """Per data-i18n key: the Latin words found under an English element, and those found outside one."""

    def __init__(self) -> None:
        super().__init__()
        self._open: list[dict[str, str | None]] = []
        self.in_english: dict[str, list[str]] = {}
        self.outside_english: dict[str, list[str]] = {}
        self.english_text_with_devanagari: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID_TAGS:
            self._open.append(dict(attrs))

    def handle_endtag(self, tag):
        if self._open:
            self._open.pop()

    def handle_data(self, data):
        key = next((a["data-i18n"] for a in reversed(self._open) if a.get("data-i18n")), None)
        if key is None:
            return
        lang = next((a["lang"] for a in reversed(self._open) if a.get("lang")), None)
        if lang == "en":
            self.in_english.setdefault(key, []).extend(LATIN_WORD.findall(data))
            if DEVANAGARI.search(data):
                self.english_text_with_devanagari.append(data)
        else:
            self.outside_english.setdefault(key, []).extend(LATIN_WORD.findall(data))


def _parsed() -> _LatinInI18nText:
    parser = _LatinInI18nText()
    parser.feed(index_html())
    return parser


def _dictionary() -> dict[str, str]:
    return json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))


def test_no_latin_word_in_the_markup_text_is_left_as_hindi() -> None:
    unmarked = {key: words for key, words in _parsed().outside_english.items() if words}
    assert not unmarked, f"Latin words outside a lang=en element: {unmarked}"


def test_every_latin_word_of_a_static_text_is_marked() -> None:
    parsed = _parsed()
    dictionary = _dictionary()
    words = {
        key: LATIN_WORD.findall(PLACEHOLDER.sub("", dictionary.get(key, "")))
        for key in parsed.in_english.keys() | parsed.outside_english.keys()
    }
    with_latin = {key: wanted for key, wanted in words.items() if wanted}
    assert with_latin, "no static text has English words: this check would pass for nothing"
    for key, wanted in with_latin.items():
        assert parsed.in_english.get(key) == wanted, f"{key}: the text has {wanted}"


def test_a_marked_run_holds_the_English_only_not_the_Hindi_around_it() -> None:
    assert _parsed().english_text_with_devanagari == []


def test_the_banner_action_line_is_marked_in_the_page_itself() -> None:
    html = index_html()
    assert '<span lang="en">ANM</span>' in html
    assert '<span lang="en">PHC</span>' in html
