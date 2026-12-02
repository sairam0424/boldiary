"""The look of the lane that closes the loop: the switched-off Send of the BP panel, the ring on the card of a
visit just saved, the larger confirmation, and the budgets of the lane (the style sheet's bytes, ui.js's lines).
The behaviour is pinned by tests/js/ui-send-gate.test.mjs, tests/js/saved-visit-in-view.test.mjs and
tests/js/open-items-text.test.mjs; the browser checks are tests/e2e/test_ui_saved_loop.py, test_ui_send_gate.py,
test_ui_one_retry.py and test_ui_open_items_pill.py (written without being run in this lane).
"""

from __future__ import annotations

import json
import re

from tests.helpers.page_markup import STATIC, declared, style_rules

CSS_BYTES = (STATIC / "styles.css").stat().st_size
UI_LINES = len((STATIC / "modules" / "ui.js").read_text(encoding="utf-8").splitlines())
HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
CSS_BUDGET_BYTES = 57344
UI_BUDGET_LINES = 1108
SEND_OFF = '#numeric-fix #numfix-send[aria-disabled="true"]'


def test_the_style_sheet_and_ui_js_stay_inside_the_budget_of_the_lane() -> None:
    assert CSS_BYTES <= CSS_BUDGET_BYTES, f"styles.css is {CSS_BYTES} bytes"
    assert UI_LINES <= UI_BUDGET_LINES, f"ui.js is {UI_LINES} lines"


def test_a_switched_off_send_is_grey_with_grey_words_and_beats_the_hover_of_the_green_one() -> None:
    off = declared(SEND_OFF)
    assert off.get("background") == "var(--surface)"
    assert off.get("color") == "var(--muted)"
    assert off.get("border-color") == "var(--edge)", "a control is never bordered in the pale line"
    assert off.get("cursor") == "not-allowed"
    assert declared(f"{SEND_OFF} .gloss").get("color") == "var(--muted)"
    # the green Send is the base look, and nothing but the attribute switches it off
    assert declared("#numfix-send").get("background") == "var(--ok)"
    # two ids and an attribute outweigh the hover rule of the green button (one id and two pseudo-classes), so a
    # hand over a switched-off Send does not turn it dark green
    hover = "#numfix-send:hover:not(:disabled)"
    assert SEND_OFF.count("#") > hover.count("#")
    assert declared(hover).get("background") == "var(--ok-ink)"


def test_the_card_of_the_saved_visit_gets_the_same_one_ring_as_the_chip_and_the_changed_row() -> (
    None
):
    ring = [
        (media, selectors, body)
        for media, selectors, body in style_rules()
        if "#saved-list li.flash" in selectors
    ]
    assert len(ring) == 1, "one rule draws the ring"
    _, selectors, body = ring[0]
    assert "#household-list .chip.flash" in selectors and "#record-rows > div.flash" in selectors
    assert body.get("outline", "").startswith("3px solid var(--focus)")
    assert body.get("animation", "").startswith("flash-fade")


def test_the_confirmation_of_a_save_is_20px_and_bold_in_the_green_of_ok() -> None:
    saved = declared('#toast[data-tone="ok"]')
    assert saved.get("font-size") == "20px" and saved.get("font-weight") == "700"
    assert saved.get("--icon") == "var(--i-check-circle)"
    assert saved.get("position") == "static", "it stands in the flow and covers no heading"


def test_the_modules_of_the_lane_use_only_words_that_the_dictionary_already_has() -> None:
    wanted = re.compile(r'"((?:field|review|numfix|save|household|typed)\.[a-z_]+)"')
    for name in ("open-items.js", "send-gate.js", "retry-focus.js", "saved-flash.js"):
        text = (STATIC / "modules" / name).read_text(encoding="utf-8")
        for key in wanted.findall(text):
            assert key in HI, f"{name} asks for {key}, which hi.json does not have"
