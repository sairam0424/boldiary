"""After a BP fix the corrected row or its button shows exactly one ring.

The corrected row is outlined for a moment (the flash that says "this changed") and its button takes the focus,
which draws the focus ring. The two used to stack, a heavy double blue line round the card. Now a row whose
button holds the keyboard focus shows the focus ring alone, and a row that is flashed for a pointer, whose
button has no focus ring, shows the flash alone. Measured 700 ms after the fix, on the computed outline and the
box-shadow of the row and of its button. The focus ring stays the one of the page (3 px, #0B57D0) for the keyboard.

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
LAXMI = "लक्ष्मी देवी"
REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
AFTER_THE_FIX_MS = 700
FOCUS_RING = {"width": "3px", "colour": "rgb(11, 87, 208)"}

# Every ring an element draws now: its outline (when it has a style, a width and a colour that shows) and any
# box-shadow that is a ring (no blur, some spread), as [kind, width, colour].
RINGS_JS = """(id) => {
  const style = getComputedStyle(document.getElementById(id));
  const found = [];
  const alpha = (colour) => { const p = /rgba?\\(([^)]*)\\)/.exec(colour); if (!p) return 0; const v = p[1].split(',').map(Number); return v.length > 3 ? v[3] : 1; };
  if (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0 && alpha(style.outlineColor) > 0.05)
    found.push(['outline', style.outlineWidth, style.outlineColor]);
  for (const shadow of style.boxShadow.match(/rgba?\\([^)]*\\)[^,]*/g) || []) {
    const lengths = (shadow.replace(/rgba?\\([^)]*\\)/, '').match(/-?[\\d.]+px/g) || []).map(parseFloat);
    if (lengths[2] === 0 && lengths[3] > 0 && alpha(shadow) > 0.05) found.push(['shadow', lengths[3] + 'px', shadow]);
  }
  return found;
}"""


def open_draft(open_ui, base_url: str) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": 1280, "height": 720})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(REPORT)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(500)
    return page


def rings(page: Page) -> dict[str, list]:
    return {
        "row": page.evaluate(RINGS_JS, "record-bp"),
        "button": page.evaluate(RINGS_JS, "bp-fix-open"),
    }


def test_a_fix_made_with_the_keyboard_shows_the_focus_ring_and_nothing_stacked_on_it(
    open_ui, base_url
):
    page = open_draft(open_ui, base_url)
    page.locator("#bp-fix-open").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#numfix-sys")).to_be_focused()
    page.keyboard.type("150")
    page.keyboard.press("Tab")
    page.keyboard.type("100")
    page.keyboard.press("Enter")
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    expect(page.locator("#bp-fix-open")).to_be_focused()
    page.wait_for_timeout(AFTER_THE_FIX_MS)
    found = rings(page)
    assert found["row"] == [], f"the flash stands on top of the focus ring: {found}"
    assert len(found["button"]) == 1, found
    kind, width, colour = found["button"][0]
    assert (width, colour) == (FOCUS_RING["width"], FOCUS_RING["colour"]), (
        f"the focus ring changed: {found}"
    )


def test_a_fix_made_with_a_tap_shows_one_ring_and_the_button_has_none(open_ui, base_url):
    page = open_draft(open_ui, base_url)
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    page.locator("#numfix-send").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    page.wait_for_timeout(AFTER_THE_FIX_MS)
    found = rings(page)
    assert len(found["row"]) + len(found["button"]) == 1, f"not exactly one ring: {found}"


def test_the_flash_alone_is_still_a_ring_and_goes_away(open_ui, base_url):
    """With nothing focused inside the row, the flash is what shows the change: one ring, then none."""
    page = open_draft(open_ui, base_url)
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    page.locator("#numfix-send").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    page.locator("#typed-input").focus()  # the focus leaves the row: no button of it holds a ring
    page.wait_for_timeout(AFTER_THE_FIX_MS)
    assert len(rings(page)["row"]) == 1
    expect(page.locator("#record-bp.flash")).to_have_count(0, timeout=3_000)
    assert rings(page)["row"] == []
