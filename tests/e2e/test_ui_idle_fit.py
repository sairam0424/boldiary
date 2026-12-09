"""The idle page fits, leaves no dead band, and its hero and rows invite the touch.

At 1280x720 and 1440x900 the whole idle page, the saved list included, is no taller than the window, so the
last line of the prototype note is not cut at its edge. On a phone (390x844, 320x568) the band between the
title and the card is no more than 40 px while the line is online, and showing the offline notice moves no
element by more than 1 px and covers no text (`showNetwork()` leaves the offline pill shown when the line
is offline, so it is held shown in both snapshots and the notice is all that changes; the pill's own
appearance is tested in test_ui_judge_pill.py). The orb of the microphone has two faint rings round it, each
household row starts with a small house (an icon with at least 3 to 1 against its row), and the line "items to
check" ends in a chevron and still takes her to the first open item when it is pressed.

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.ui_geometry import BOX_JS, COVERED_JS, ICON_JS

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
LAPTOPS = [pytest.param(1280, 720, id="1280x720"), pytest.param(1440, 900, id="1440x900")]
PHONES = [pytest.param(390, 844, id="390x844"), pytest.param(320, 568, id="320x568")]
BAND_MAX_PX = 40
MOVE_MAX_PX = 1
MIN_ICON_CONTRAST = 3.0
HALO_BELOW_ORB_MAX_PX = 14  # the letters of the label under the orb start about 16 px below it
LAXMI = "लक्ष्मी देवी"
# A report that says nothing about the pressure: the BP row is amber and the open-items line stands in the bar.
REPORT_WITHOUT_BP = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है।"
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000

PAGE_JS = """() => {
  const box = (selector) => { const b = document.querySelector(selector).getBoundingClientRect(); return { top: b.top + scrollY, bottom: b.bottom + scrollY }; };
  const lines = [...document.querySelectorAll('#honesty p')].map((p) => {
    const b = p.getBoundingClientRect();
    return { top: b.top, bottom: b.bottom, size: parseFloat(getComputedStyle(p).fontSize), shown: b.height > 0 };
  });
  return { scrollHeight: document.documentElement.scrollHeight, windowHeight: innerHeight,
           scrollWidth: document.documentElement.scrollWidth, windowWidth: innerWidth,
           title: box('#topbar h1'), card: box('#workbench'), lines };
}"""
# The top and left of every element but the offline notice, to compare before and after the notice shows. The
# offline pill is in the list: it is held shown in both snapshots, so it may not move by more than 1 px either
# (its own appearance, the row it may add to the strip, is tested in test_ui_judge_pill.py).
POSITIONS_JS = """() => [...document.querySelectorAll('body *')]
  .filter((element) => !element.closest('#net-banner'))
  .map((element) => { const b = element.getBoundingClientRect(); return [element.id || element.localName, b.top, b.left]; })"""
SHADOWS_JS = """(selector) => {
  const text = getComputedStyle(document.querySelector(selector), '::before').boxShadow;
  const shadows = text.match(/rgba?\\([^)]*\\)[^,]*/g) || [];
  return shadows.map((shadow) => {
    const colour = /rgba?\\(([^)]*)\\)/.exec(shadow)[1].split(',').map(Number);
    const lengths = (shadow.replace(/rgba?\\([^)]*\\)/, '').match(/-?[\\d.]+px/g) || []).map(parseFloat);
    return { alpha: colour.length > 3 ? colour[3] : 1, spread: lengths[3] ?? 0, blur: lengths[2] ?? 0, down: lengths[1] ?? 0 };
  });
}"""
HOUSE_JS = """() => [...document.querySelectorAll('#household-list li button')].map((button) => {
  const icon = getComputedStyle(button, '::before');
  const own = button.getBoundingClientRect();
  const name = button.children[0].getBoundingClientRect();
  return { mask: icon.maskImage || icon.webkitMaskImage || 'none', width: parseFloat(icon.width),
           colour: icon.backgroundColor, ground: getComputedStyle(button).backgroundColor,
           iconLeft: own.left + parseFloat(icon.left), nameLeft: name.left };
})"""


def open_sized(open_ui, base_url: str, width: int, height: int) -> Page:
    """The idle page of an empty day: the list of saved visits is answered empty, whatever an earlier test of the
    session saved in the shared store (the idle page is measured with nothing saved)."""
    page = open_ui(base_url).page
    page.route(
        "**/api/visits",
        lambda route: (
            route.fulfill(status=200, content_type="application/json", body="[]")
            if route.request.method == "GET"
            else route.continue_()
        ),
    )
    page.set_viewport_size({"width": width, "height": height})
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_selector("body[data-state]:not([data-state='booting'])")
    page.wait_for_timeout(500)
    return page


def luminance(colour: str) -> float:
    channels = [float(c) for c in re.findall(r"[\d.]+", colour)[:3]]
    linear = [
        c / 255 / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4
        for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---- the idle page fits ----


@pytest.mark.parametrize(("width", "height"), LAPTOPS)
def test_the_idle_page_is_no_taller_than_the_window_and_shows_both_lines_of_the_note(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    measured = page.evaluate(PAGE_JS)
    where = f"idle at {width}x{height}"
    assert measured["scrollHeight"] <= measured["windowHeight"], (
        f"{where}: the page is {measured['scrollHeight']} px tall in a window of {measured['windowHeight']} px"
    )
    assert measured["scrollWidth"] <= measured["windowWidth"], (
        f"{where}: the page is wider than the window"
    )
    assert len(measured["lines"]) == 2
    for line in measured["lines"]:
        assert line["shown"] and line["size"] >= 16, (where, line)
        assert 0 <= line["top"] and line["bottom"] <= measured["windowHeight"], (
            f"{where}: a line of the note is cut at the edge of the window: {line}"
        )


@pytest.mark.parametrize(("width", "height"), PHONES)
def test_a_phone_has_no_dead_band_under_the_title_and_the_offline_notice_moves_nothing(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    measured = page.evaluate(PAGE_JS)
    band = measured["card"]["top"] - measured["title"]["bottom"]
    where = f"idle at {width}x{height}"
    assert band <= BAND_MAX_PX, f"{where}: {band:.0f} px of nothing between the title and the card"
    pill = page.locator("#offline-ok")
    expect(pill).to_be_hidden()  # online: the pill is not drawn
    # showNetwork() leaves the pill shown when offline, so it is held shown in both snapshots: going
    # offline then moves nothing by more than 1 px at any width. The pill's own appearance (its row, the
    # growth of the strip) is tested in test_ui_judge_pill.py.
    page.evaluate("document.getElementById('offline-ok').hidden = false")
    before = page.evaluate(POSITIONS_JS)
    page.context.set_offline(True)
    expect(page.locator("#net-banner")).to_be_visible()
    expect(pill).to_be_visible()  # offline: it is, and nothing else may move for it
    page.wait_for_timeout(300)
    after = page.evaluate(POSITIONS_JS)
    assert len(before) == len(after)
    moved = [
        (a[0], round(b[1] - a[1], 1), round(b[2] - a[2], 1))
        for a, b in zip(before, after, strict=True)
        if abs(b[1] - a[1]) > MOVE_MAX_PX or abs(b[2] - a[2]) > MOVE_MAX_PX
    ]
    assert moved == [], f"{where}: showing the offline notice and the offline pill moved {moved}"
    covered = page.evaluate(COVERED_JS, {"ids": ["net-banner"], "scope": None})
    assert covered == [], f"{where}: the offline notice is over text: {covered}"
    notice = page.evaluate(BOX_JS, "#net-banner")
    assert notice["height"] <= 88, f"{where}: the notice is {notice['height']:.0f} px tall"
    page.context.set_offline(False)
    expect(pill).to_be_hidden()  # online again: the pill goes


# ---- the hero and the rows ----


def test_the_ready_orb_has_two_faint_rings_round_its_own(open_ui, base_url):
    page = open_sized(open_ui, base_url, 1280, 720)
    shadows = page.evaluate(SHADOWS_JS, "#mic-button")
    rings = [s for s in shadows if s["blur"] == 0 and s["spread"] > 0]
    assert len(rings) >= 4, (
        f"the orb has {len(rings)} rings, not its own two and a halo of two: {shadows}"
    )
    halo = [s for s in rings if s["spread"] > 9]
    assert len(halo) == 2, f"expected two halo rings beyond the solid one: {halo}"
    assert all(s["alpha"] <= 0.2 for s in halo), f"the halo is not faint: {halo}"
    assert halo[0]["spread"] < halo[1]["spread"]
    # the letters of the label start 16 px under the orb: no ring may reach down that far, or the tint is behind them
    lowest = max(s["spread"] + s["down"] for s in halo)
    assert lowest <= HALO_BELOW_ORB_MAX_PX, (
        f"a ring of the halo reaches {lowest:.0f} px under the orb, to the letters of the label: {halo}"
    )
    orb = page.evaluate(
        "() => parseFloat(getComputedStyle(document.getElementById('mic-button'), '::before').width)"
    )
    assert orb >= 144, "the orb is still the big control"


@pytest.mark.parametrize(("width", "height"), [*LAPTOPS, *PHONES])
def test_every_household_row_starts_with_a_house_that_can_be_seen(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    icons = page.evaluate(ICON_JS, {"selector": "#household-list li button", "names": ["--i-home"]})
    assert icons["own"] == icons["tokens"]["--i-home"], "the rows have no house"
    rows = page.evaluate(HOUSE_JS)
    assert len(rows) == HOUSEHOLDS
    for row in rows:
        assert row["mask"] != "none" and row["width"] >= 20, row
        assert row["iconLeft"] < row["nameLeft"], f"the house is not at the start of the row: {row}"
        assert contrast(row["colour"], row["ground"]) >= MIN_ICON_CONTRAST, row


def open_draft_with_the_bp_missing(page: Page) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(REPORT_WITHOUT_BP)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )


# the sizes of the brief and the Android phones that most workers carry: the chevron is on the line at each
CHEVRON_SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    *PHONES,
    pytest.param(375, 667, id="375x667"),
    pytest.param(360, 640, id="360x640"),
]
LINE_ONE_ROW_MAX_PX = 56  # 48 px is the line; two lines of its words would be about 80


@pytest.mark.parametrize(("width", "height"), CHEVRON_SIZES)
def test_the_items_to_check_line_ends_in_a_chevron_and_still_jumps_to_the_open_item(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    open_draft_with_the_bp_missing(page)
    line = page.locator("#open-items")
    expect(line).to_be_visible()
    icons = page.evaluate(ICON_JS, {"selector": "#open-items", "names": ["--i-chevron"]})
    after = page.evaluate(
        """() => { const line = document.getElementById('open-items');
                   const s = getComputedStyle(line, '::after');
                   return { mask: s.maskImage || s.webkitMaskImage || 'none', width: parseFloat(s.width),
                            display: s.display, height: line.getBoundingClientRect().height,
                            overflows: line.scrollWidth > line.clientWidth }; }"""
    )
    where = f"{width}x{height}"
    assert after["display"] != "none", f"{where}: the chevron is not drawn on the line"
    assert after["mask"] != "none" and after["width"] >= 16, f"no chevron on the line: {after}"
    assert after["height"] <= LINE_ONE_ROW_MAX_PX and not after["overflows"], (
        f"{where}: the chevron made the line wrap or run out of its button: {after}"
    )
    assert after["mask"] == icons["tokens"]["--i-chevron"], (
        "the line ends in something other than the chevron"
    )
    # a tap still takes her to the first open item and puts the focus on its button
    page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
    line.click()
    expect(page.locator("#record-bp")).to_be_in_viewport()
    expect(page.locator("#bp-fix-open")).to_be_focused()
