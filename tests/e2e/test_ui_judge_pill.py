"""The offline pill tells the truth: it is drawn only while the browser is offline (lane R7P1: NB1).

The pill "इंटरनेट के बिना चल रहा है" used to stand in the status strip in every state, online included, so it was
no evidence of anything. It now carries the `hidden` attribute in the markup (no flash before the script runs)
and `showNetwork()` of app.js shows it only while `navigator.onLine` is false, together with the offline
notice, on the `offline` and `online` events of the window. Checked on a laptop and on a phone with the
browser's own switch (`context.set_offline`): hidden online, drawn offline with its words, hidden again when the
line is back, and again on a second round trip. The sizes run from 1280x720 down to 320x568 and take in the
widths where the pill wraps or is borderline (600x900, 853x480, 360x640): drawn, it lies inside the window
width, overlaps no other chip of the strip and, when the chips fit one row by their measured widths, shares the
row of the chip before it. No size lies between 600 and 853 px wide: that band is not sampled, the decision
from the measured widths (below) is what stands for it.

The pill's own growth is measured too, once per size: the position list and the bottom of `#status-pills` are
read online (pill hidden) and offline (pill shown) and `offline_shift_failures` of tests/helpers/ui_geometry.py
judges them. Before the strip or inside it nothing moves more than 1 px; after the strip the blocks go down by
0 to G + 1 px and sideways by 1 px at most; G, the growth of the strip, is at most one chip row
(`PILL_ROW_MAX_PX`, 44 px, an UNMEASURED conservative estimate: the first muted batch measures it) at every
width and at most 1 px when the chips share one row.

Whether they share one row is MEASURED, not read off the viewport: `ONE_ROW_JS` adds the widths of the drawn
chips and the gaps between them and compares the sum with the width of the strip. The status chip says "not
available" when the app has no speech engine (the fixture app has none unless BOLDIARY_URL is set) and is then
about 300 px wide, so a fixed width such as 853 px could turn the test red for the status text and not for the
pill. The viewport rule (`ONE_ROW_FROM_PX`) is printed next to the measure for comparison and judges nothing.

The numbers reach a report only if pytest shows the output of passing cases: a muted batch runs this file with
`-rP` (or `-s`) and reads two lines per case, `offline_pill_growth <w>x<h> G=<px>` and
`offline_pill_chips <w>x<h> one_row=... widths=[...] gap=... client=...`. G and the cap are in every failure
message too. The three tests of the offline NOTICE (idle_fit, phone_header, notice_clear) hold this pill shown
in both snapshots, keep it in their position lists and keep the strict 1 px rule.

Typed flow not needed, no speech engine, no saved visit and no date: nothing here depends on leftover data.

The file name starts with test_ui_ and sorts after test_ui_contract.py: the session browser that `open_ui`
starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until
from tests.helpers.ui_geometry import (
    BELOW_PILLS_JS,
    ONE_ROW_FROM_PX,
    ONE_ROW_JS,
    PILL_ROW_MAX_PX,
    PILLS_BOTTOM_JS,
    offline_shift_failures,
)

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(600, 900, id="600x900"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(360, 640, id="360x640"),
    pytest.param(320, 568, id="320x568"),
]
SETTLE_MS = 300
SAME_ROW_PX = 1.0
OVERLAP_SLACK_PX = 0.5
PILL = "#offline-ok"
NOTICE = "#net-banner"
ONLINE_JS = "() => navigator.onLine"
DISPLAY_JS = "() => getComputedStyle(document.getElementById('offline-ok')).display"


# The pill and every other drawn child of the strip, as boxes (the pill's own, and the chip just before it).
PLACE_JS = """() => {
  const pill = document.getElementById('offline-ok');
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { id: el.id, left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
  };
  const before = pill.previousElementSibling;
  return {
    viewport: window.innerWidth,
    pill: box(pill),
    previous: before ? box(before) : null,
    others: Array.from(document.getElementById('status-pills').children)
      .filter((el) => el !== pill).map(box).filter((b) => b.width > 0 && b.height > 0),
  };
}"""

# The top and left of every element but the offline notice and the pill itself, and whether the element is after
# the status strip (`#status-pills`) and outside it: those may follow the strip's growth, the others may not move.
POSITIONS_JS = """() => {
  const below = BELOW_PILLS;
  return [...document.querySelectorAll('body *')]
    .filter((el) => !el.closest('#net-banner') && !el.closest('#offline-ok'))
    .map((el) => { const b = el.getBoundingClientRect(); return [el.id || el.localName, b.top, b.left, below(el)]; });
}""".replace("BELOW_PILLS", BELOW_PILLS_JS)


def overlaps(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Two boxes share area (a touching edge and a sub-pixel rounding do not count)."""
    return (
        a["left"] < b["right"] - OVERLAP_SLACK_PX
        and b["left"] < a["right"] - OVERLAP_SLACK_PX
        and a["top"] < b["bottom"] - OVERLAP_SLACK_PX
        and b["top"] < a["bottom"] - OVERLAP_SLACK_PX
    )


def assert_placed(found: dict[str, Any], width: int, one_row: bool) -> None:
    """The drawn pill is inside the window width, on no other chip and, when the chips fit one row by their
    measured widths, on the row of the previous chip."""
    pill, window = found["pill"], found["viewport"]
    assert pill["left"] >= 0 and pill["right"] <= window, (width, window, pill)
    for other in found["others"]:
        assert not overlaps(pill, other), (width, pill, other)
    previous = found["previous"]
    assert previous and previous["id"] == "status" and previous["width"] > 0, previous
    if one_row:
        assert abs(pill["top"] - previous["top"]) <= SAME_ROW_PX, (width, pill, previous)


def open_page(open_ui, base_url: str, width: int, height: int) -> Page:
    """The page once the app has booted: no household count, no saved visit, no date is waited for."""
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.wait_for_timeout(300)
    return page


def measure_chips(page: Page, width: int, height: int) -> dict[str, Any]:
    """Do the drawn chips of the strip fit one row by their widths? Prints the numbers (see the docstring)."""
    chips: dict[str, Any] = page.evaluate(ONE_ROW_JS)
    widths = [round(chip_width, 1) for chip_width in chips["widths"]]
    print(
        f"offline_pill_chips {width}x{height} one_row={chips['one_row']} widths={widths}"
        f" gap={chips['gap']:.1f} client={chips['client']}"
        f" viewport_rule_one_row={width >= ONE_ROW_FROM_PX}"
    )
    return chips


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pill_is_not_drawn_while_the_line_is_online(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    assert page.evaluate(ONLINE_JS) is True
    pill = page.locator(PILL)
    expect(pill).to_have_count(1)
    expect(pill).to_have_attribute("hidden", "")
    expect(pill).to_be_hidden()
    assert page.evaluate(DISPLAY_JS) == "none"
    expect(page.get_by_text(HI["status.offline_ok"], exact=True)).to_be_hidden()
    expect(page.locator(NOTICE)).to_be_hidden()


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pill_is_drawn_with_its_words_while_the_line_is_offline(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    pill = page.locator(PILL)
    expect(pill).to_be_hidden()
    page.context.set_offline(True)
    expect(pill).to_be_visible()
    expect(pill).to_have_text(HI["status.offline_ok"])
    assert page.evaluate(ONLINE_JS) is False
    assert pill.get_attribute("hidden") is None
    assert page.evaluate(DISPLAY_JS) != "none"
    box = pill.bounding_box()
    assert box and box["width"] > 0 and box["height"] > 0, box
    expect(page.locator(NOTICE)).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    found = page.evaluate(PLACE_JS)
    assert_placed(found, width, measure_chips(page, width, height)["one_row"])
    page.context.set_offline(False)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pill_is_hidden_again_when_the_line_comes_back(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    pill = page.locator(PILL)
    for _round in range(2):
        page.context.set_offline(True)
        expect(pill).to_be_visible()
        page.context.set_offline(False)
        expect(pill).to_be_hidden()
        expect(pill).to_have_attribute("hidden", "")
        assert page.evaluate(ONLINE_JS) is True
        expect(page.locator(NOTICE)).to_be_hidden()


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pills_own_row_is_capped_and_only_what_follows_the_strip_moves_for_it(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    pill = page.locator(PILL)
    expect(pill).to_be_hidden()  # online: the pill is not drawn
    before = page.evaluate(POSITIONS_JS)
    bottom_before = page.evaluate(PILLS_BOTTOM_JS)
    page.context.set_offline(True)
    expect(pill).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    after = page.evaluate(POSITIONS_JS)
    growth = page.evaluate(PILLS_BOTTOM_JS) - bottom_before  # G
    chips = measure_chips(page, width, height)  # offline, pill shown, strip settled
    page.context.set_offline(False)
    print(f"offline_pill_growth {width}x{height} G={growth:.1f}")
    assert [row[0] for row in before] == [row[0] for row in after]
    moves = [
        (was[0], now[2] - was[2], now[1] - was[1], was[3])
        for was, now in zip(before, after, strict=True)
    ]
    failures = offline_shift_failures(
        moves, growth, width, max_growth=PILL_ROW_MAX_PX, one_row=chips["one_row"]
    )
    assert failures == [], (
        f"{width}x{height}: the pill moved more than its own row: G = {growth:.1f} px"
        f" (cap {PILL_ROW_MAX_PX} px; one row = {chips['one_row']} from the chip widths {chips['widths']}"
        f" and gap {chips['gap']} in {chips['client']} px, the viewport rule says"
        f" {width >= ONE_ROW_FROM_PX}): {failures}"
    )
