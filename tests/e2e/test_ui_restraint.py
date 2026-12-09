"""The draft and the lists show restraint (lane R4: R4-3).

The source tags are 16 px grey pills with no outline; a household row and a saved visit have a one-pixel edge all
round and no 4 px dark rule on the left, while a record card keeps its left rule (its colour and style carry the
heard, doubtful, missing and corrected state) and the heard-words mark; the button "बीपी लिखिए" shows one focus
ring of 3 px at an offset of 2 px, for the keyboard only, that stays inside its card at 390x844 and 1280x720.

The one BP number format is NOT pinned here: the heard "150 / 100" of the chip and of "आपने कहा" is the server's own
text of the words as they were heard (app/domain), and the page shows it as given.

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast
from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]
RING_PX, RING_OFFSET_PX, RING_CLEAR_PX = 3, 2, 4

TAGS_JS = """() => [...document.querySelectorAll('#record-rows .source')].map((el) => {
  const s = getComputedStyle(el);
  return { text: el.textContent, border: parseFloat(s.borderTopWidth), size: parseFloat(s.fontSize), weight: s.fontWeight,
           fill: s.backgroundColor, ink: s.color, ground: getComputedStyle(el.parentElement).backgroundColor,
           radius: s.borderTopLeftRadius };
})"""
EDGES_JS = """(selector) => [...document.querySelectorAll(selector)].map((el) => {
  const s = getComputedStyle(el);
  return { top: parseFloat(s.borderTopWidth), left: parseFloat(s.borderLeftWidth), right: parseFloat(s.borderRightWidth),
           state: el.dataset.status || el.getAttribute('aria-pressed') || '' };
})"""
CARD_MARKS_JS = """() => [...document.querySelectorAll('#record-rows > div')].map((el) => {
  const s = getComputedStyle(el), mark = getComputedStyle(el, '::before');
  return { id: el.id, status: el.dataset.status, source: el.dataset.source, left: parseFloat(s.borderLeftWidth),
           leftStyle: s.borderLeftStyle, mask: mark.maskImage || mark.webkitMaskImage || 'none' };
})"""
RING_JS = """() => {
  const button = document.getElementById('bp-fix-open'), card = document.getElementById('record-bp');
  const s = getComputedStyle(button), c = getComputedStyle(card);
  const b = button.getBoundingClientRect(), k = card.getBoundingClientRect();
  const reach = parseFloat(s.outlineWidth) + parseFloat(s.outlineOffset);
  return { width: parseFloat(s.outlineWidth), offset: parseFloat(s.outlineOffset), style: s.outlineStyle,
           colour: s.outlineColor, cardOutline: c.outlineStyle === 'none' ? 0 : parseFloat(c.outlineWidth),
           right: b.right + reach, edge: k.right - parseFloat(c.borderRightWidth),
           top: b.top - reach, cardTop: k.top + parseFloat(c.borderTopWidth) };
}"""


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#bp-fix-open")).to_be_visible(timeout=DRAFT_WAIT_MS)
    page.wait_for_timeout(800)
    return page


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_source_tags_are_sixteen_pixel_grey_pills_with_no_outline(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    tags = page.evaluate(TAGS_JS)
    assert tags, "no source tag on the card"
    for tag in tags:
        where = f"{tag['text']!r} at {width}x{height}"
        assert tag["border"] == 0, f"{where}: an outline of {tag['border']} px"
        assert tag["size"] >= 16 and tag["weight"] in {"400", "500"}, f"{where}: {tag}"
        assert tag["fill"] != tag["ground"], f"{where}: no fill of its own"
        assert contrast(tag["ink"], tag["fill"]) >= 4.5, f"{where}: {tag}"
        assert tag["radius"] not in ("0px", ""), where


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_households_have_no_dark_rule_on_the_left_and_the_record_cards_keep_theirs(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    rows = page.evaluate(EDGES_JS, "#household-list li button")
    assert len(rows) == HOUSEHOLDS
    for row in rows:
        assert row["left"] == row["right"] == row["top"] == 1, (
            f"a household row has an uneven edge: {row}"
        )
    cards = page.evaluate(CARD_MARKS_JS)
    plain = [c for c in cards if c["status"] == "ok" and not c["source"] == "correction"]
    assert plain and all(c["left"] == 4 and c["leftStyle"] == "solid" for c in plain), plain
    states = {(c["leftStyle"], c["status"], c["source"]) for c in cards}
    assert len(states) >= 2, "the state of a card is no longer carried by its edge"
    assert all(c["mask"] != "none" for c in cards), "a card lost its mark (the heard-words icon)"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_bp_button_shows_one_focus_ring_for_the_keyboard_at_an_offset_of_two_pixels(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    page.locator("#bp-fix-open").focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")  # the keyboard brings the focus back to the button
    expect(page.locator("#bp-fix-open")).to_be_focused()
    ring = page.evaluate(RING_JS)
    where = f"{width}x{height}"
    assert ring["style"] == "solid" and ring["width"] == RING_PX, f"{where}: {ring}"
    assert ring["offset"] == RING_OFFSET_PX, (
        f"{where}: the ring is {ring['offset']} px from the button"
    )
    assert ring["cardOutline"] == 0, f"{where}: a second ring stands on the card: {ring}"
    assert ring["edge"] - ring["right"] >= RING_CLEAR_PX, (
        f"{where}: the ring touches the edge of its card: {ring}"
    )
    assert ring["top"] - ring["cardTop"] >= 0, (
        f"{where}: the ring runs out of the top of its card: {ring}"
    )
