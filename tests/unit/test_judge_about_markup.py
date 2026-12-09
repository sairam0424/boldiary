"""The markup of the About sheet (lane R7 tier P1, R7-4, the markup half).

A quiet icon button at the end of the top bar opens a native `<dialog>` that stands after `</main>`. It is not
open on load (there is no tour). It holds the title, three rows that reuse words the page already says (each with
an English line for judges), an empty container for the sample picker (lane R7-5), the probe button, the line
that tells what the probe saw, and the close button. This file pins the markup and its words; the look is
pinned in the style tests, and the script that opens it is pinned by the jstests.

The words of the two results (`about.blocked`, `about.not_blocked`) are not in the markup: the result line is
empty until the probe has run, and a script writes one of the two into it.
"""

from __future__ import annotations

import json
import re

from tests.helpers.page_markup import STATIC, Element, index_html, parse_page

HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
HTML = index_html()

FIXED_IDS = (
    "about-open",
    "about-sheet",
    "about-title",
    "about-samples",
    "about-probe",
    "about-result",
    "about-close",
)
NEW_KEYS = {
    "about.open": "इस प्रोटोटाइप के बारे में",
    "about.probe": "बाहर भेजकर देखिए",
    "about.blocked": "रोका गया: ब्राउज़र ने यह एक परीक्षण अनुरोध रोक दिया",
    "about.not_blocked": "रोका नहीं गया",
    "about.pick": "दूसरा नमूना चुनिए",
    "about.blocked_gloss": "Blocked: the browser refused this one test request",
    "about.not_blocked_gloss": "No refusal was seen within a second: tell the builder",
}
RESULT_KEYS = (
    "about.blocked",
    "about.not_blocked",
    "about.blocked_gloss",
    "about.not_blocked_gloss",
)
IN_THE_MARKUP = ("about.open", "about.probe", "about.pick")
REUSED_KEYS = ("demo.chip", "privacy.note", "disclaimer.prototype", "numfix.close")
ENGLISH_LINES = (
    "About this prototype",
    "Demo data: every patient is fictional.",
    "Microphone audio is not saved; only the written record is kept.",
    "This is a prototype, not for patient care. The danger-sign list has not yet been checked by a clinician.",
    "Choose another sample",
    "Test: try one request to the outside",
    "Close",
)


def _sheet_html() -> str:
    start = HTML.index('<dialog id="about-sheet"')
    return HTML[start : HTML.index("</dialog>", start)]


def _glosses(element: Element) -> list[Element]:
    return [
        e
        for e in element.walk()[1:]
        if e.tag == "small" and e.attrs.get("class") == "gloss" and e.attrs.get("lang") == "en"
    ]


def _keys(element: Element) -> set[str]:
    return {e.attrs["data-i18n"] for e in element.walk() if e.attrs.get("data-i18n")}


# ---- where the sheet stands ----


def test_the_sheet_is_a_dialog_after_main_and_it_is_not_open_on_load() -> None:
    page = parse_page()
    sheet = page.by_id("about-sheet")
    assert sheet.tag == "dialog"
    assert "open" not in sheet.attrs, "no tour: the sheet is shut until the button is pressed"
    assert HTML.index("</main>") < HTML.index('<dialog id="about-sheet"') < HTML.index("</body>")
    assert sheet.parent is not None and sheet.parent.tag == "body"
    body_children = [c.attrs.get("id") or c.tag for c in sheet.parent.children]
    assert body_children[-2:] == ["main", "about-sheet"], body_children


def test_the_sheet_is_named_by_its_title_and_the_title_takes_the_focus() -> None:
    page = parse_page()
    sheet, title = page.by_id("about-sheet"), page.by_id("about-title")
    assert sheet.attrs.get("aria-labelledby") == "about-title"
    assert title.tag == "h2" and title.attrs.get("tabindex") == "-1"
    assert title.parent is sheet or title in sheet.walk()
    assert [c.tag for c in title.children] == ["span", "small"]
    assert title.children[0].attrs.get("data-i18n") == "about.open"


def test_the_trigger_is_the_last_child_of_the_top_bar_after_the_switch() -> None:
    page = parse_page()
    bar, trigger = page.by_id("topbar"), page.by_id("about-open")
    assert trigger.parent is bar and bar.children[-1] is trigger
    order = [c.attrs.get("id") or c.tag for c in bar.children]
    assert order == ["h1", "steps-top", "theme-toggle", "net-banner", "about-open"], order
    assert order.index("about-open") > order.index("theme-toggle")


def test_the_trigger_is_an_icon_with_its_words_for_the_name_and_one_english_gloss() -> None:
    trigger = parse_page().by_id("about-open")
    assert trigger.tag == "button" and trigger.attrs.get("type") == "button"
    assert trigger.attrs.get("aria-haspopup") == "dialog"
    assert "aria-label" not in trigger.attrs and "title" not in trigger.attrs, (
        "its words are its name"
    )
    assert [c.tag for c in trigger.children] == ["svg", "span", "small"]
    glyph, label, gloss = trigger.children
    assert glyph.attrs.get("aria-hidden") == "true"
    assert not [e for e in glyph.walk() if "style" in e.attrs], "strict CSP: no style attribute"
    assert label.attrs.get("data-i18n") == "about.open"
    assert len(_glosses(trigger)) == 1 and gloss.attrs.get("class") == "gloss"


# ---- the fixed ids ----


def test_every_fixed_id_is_on_the_page_once_with_a_test_id_equal_to_it() -> None:
    page = parse_page()
    for name in FIXED_IDS:
        assert page.by_id(name).attrs.get("data-testid") == name, name


def test_the_result_line_is_a_status_line_and_empty_until_the_probe_has_run() -> None:
    line = parse_page().by_id("about-result")
    assert line.tag == "p" and line.attrs.get("role") == "status"
    assert not line.children and "data-i18n" not in line.attrs
    assert '<p id="about-result" data-testid="about-result" role="status"></p>' in HTML


def test_the_picker_is_a_collapsed_details_with_one_summary_and_an_empty_list() -> None:
    samples = parse_page().by_id("about-samples")
    assert samples.tag == "details" and "hidden" in samples.attrs, (
        "lane R7-5 shows it once the clips are known"
    )
    assert "open" not in samples.attrs, "collapsed: the closed sheet keeps its height"
    assert [c.tag for c in samples.children] == ["summary", "ul"]
    summary, items = samples.children
    assert summary.attrs.get("id") == "about-pick"
    assert summary.attrs.get("data-testid") == "about-pick"
    assert [c.tag for c in summary.children] == ["span", "small"]
    assert summary.children[0].attrs.get("data-i18n") == "about.pick"
    assert len(_glosses(summary)) == 1
    assert not [e for e in samples.walk() if e.tag in {"button", "h3"}], "the summary is no button"
    assert not items.children


def test_the_probe_and_the_close_button_share_one_actions_row_before_the_result_line() -> None:
    sheet = parse_page().by_id("about-sheet")
    rows = [e for e in sheet.walk() if e.attrs.get("class") == "about-actions"]
    assert len(rows) == 1
    actions = rows[0]
    assert actions.tag == "div" and actions.parent is sheet
    assert [c.attrs.get("id") for c in actions.children] == ["about-probe", "about-close"]


def test_the_children_of_the_sheet_come_in_the_order_of_the_brief() -> None:
    sheet = parse_page().by_id("about-sheet")
    names = [c.attrs.get("id") or c.attrs.get("class") or c.tag for c in sheet.children]
    assert names == [
        "about-title",
        "about-row",
        "about-row",
        "about-row",
        "about-samples",
        "about-actions",
        "about-result",
    ], names


def test_every_button_of_the_sheet_has_one_english_gloss() -> None:
    page = parse_page()
    sheet = page.by_id("about-sheet")
    buttons = [e for e in sheet.walk() if e.tag == "button"]
    assert [b.attrs.get("id") for b in buttons] == ["about-probe", "about-close"]
    for button in [*buttons, page.by_id("about-open")]:
        assert button.attrs.get("type") == "button", button.attrs.get("id")
        assert button.attrs.get("data-testid") == button.attrs.get("id")
        assert len(_glosses(button)) == 1, button.attrs.get("id")
    assert page.by_id("about-close").children[0].attrs.get("data-i18n") == "numfix.close"
    assert page.by_id("about-probe").children[0].attrs.get("data-i18n") == "about.probe"


# ---- the words ----


def test_the_three_rows_reuse_the_existing_hindi_and_each_has_an_english_line() -> None:
    sheet = parse_page().by_id("about-sheet")
    rows = [e for e in sheet.walk() if e.attrs.get("class") == "about-row"]
    assert len(rows) == 3
    used = [next(c for c in row.children if c.attrs.get("data-i18n")) for row in rows]
    assert [u.attrs["data-i18n"] for u in used] == [
        "demo.chip",
        "privacy.note",
        "disclaimer.prototype",
    ]
    for row in rows:
        assert len(_glosses(row)) == 1
    assert set(REUSED_KEYS) <= set(HI), "reused keys exist, none of them is new"
    assert set(REUSED_KEYS) <= _keys(sheet)


def test_the_english_lines_are_the_ones_of_the_brief() -> None:
    trigger_start = HTML.index('<button id="about-open"')
    trigger_html = HTML[trigger_start : HTML.index("</button>", trigger_start)]
    found = re.findall(
        r'<small class="gloss" lang="en">([^<]*)</small>', trigger_html + _sheet_html()
    )
    for line in ENGLISH_LINES:
        # the trigger and the title say the same words: one line each, nowhere else
        assert found.count(line) == (2 if line == "About this prototype" else 1), line
    assert len(found) == len(ENGLISH_LINES) + 1


def test_the_seven_new_keys_are_exactly_the_about_keys_of_the_dictionary() -> None:
    assert {k: v for k, v in HI.items() if k.startswith("about.")} == NEW_KEYS
    assert len(NEW_KEYS) == 7, (
        "the five of the brief and the two English lines of the probe results"
    )


def test_the_keys_the_markup_shows_are_used_by_data_i18n_and_say_what_the_dictionary_says() -> None:
    page = parse_page()
    used = {e.attrs["data-i18n"] for e in page.elements if e.attrs.get("data-i18n")}
    assert set(IN_THE_MARKUP) <= used
    for key in IN_THE_MARKUP:
        assert f'data-i18n="{key}">{NEW_KEYS[key]}<' in HTML, key
    for key in RESULT_KEYS:
        assert key not in used, (
            f"{key} is written by the script into the result line, not by the markup"
        )
        assert NEW_KEYS[key] not in HTML, f"the words of {key} are not in the markup"


def test_the_probe_address_is_not_written_in_the_page() -> None:
    assert "offline-check" not in HTML, (
        "the one literal lives in modules/send-probe.js and nowhere else"
    )
