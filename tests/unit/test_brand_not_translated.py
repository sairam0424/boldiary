"""The app's name is never machine-translated.

The page is Hindi (`<html lang="hi">`). Chrome offers to translate a Hindi page for a reader whose
browser is English, and "बोल" is the Hindi word for "lyrics", so the heading came out as "Lyrics
Diary" (reported by the owner on 12 Dec 2026). The owner chose to protect the brand name only; the
rest of the page is left to the browser. The heading span that carries the name is marked
`translate="no"`. The `<title>` is left alone: it starts with the plain English "BolDiary", and two
older tests pin the literal `<title>BolDiary`.
"""

import re

from tests.helpers.page_markup import index_html


def test_the_page_stays_hindi() -> None:
    assert re.search(r'<html[^>]*\blang="hi"', index_html())


def test_the_name_in_the_heading_is_marked_do_not_translate() -> None:
    found = re.search(r'<h1>\s*<span\b([^>]*\bdata-i18n="app\.name"[^>]*)>', index_html())
    assert found is not None, "the heading no longer has the span that carries app.name"
    assert 'translate="no"' in found.group(1)
