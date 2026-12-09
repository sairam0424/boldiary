"""A focused control is never covered by the pinned bar (WCAG 2.2, 2.4.11 Focus Not Obscured).

With a draft open the decision bar is pinned to the bottom of the window. A control that takes the focus
must not end up behind it: the room the page keeps for the bar when it scrolls a focused control into view is
as tall as the bar really is, not a guess. Tab and Shift+Tab are pressed through every focusable control of
the draft page at four window sizes and the box of each focused control is compared with the box of the
bar; then the bar is made taller than any guess (the way a larger text size makes it) and the control in
the card is focused from the top of the page. Typed flow only: it needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 600
EDGE_PX = 1
MAX_TABS = 60
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]

# The focused control: what it is and where, and the bar: where it is. `hidden` is true when the two meet.
FOCUS_JS = """() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  const bar = document.getElementById('decision-bar');
  const box = el.getBoundingClientRect();
  const pinned = bar && !bar.closest('[hidden]') ? bar.getBoundingClientRect() : null;
  const meets = pinned
    ? Math.min(box.right, pinned.right) - Math.max(box.left, pinned.left) > EDGE &&
      Math.min(box.bottom, pinned.bottom) - Math.max(box.top, pinned.top) > EDGE
    : false;
  return {
    id: el.id || el.tagName.toLowerCase(),
    key: [...document.querySelectorAll('*')].indexOf(el),
    inBar: Boolean(bar && bar.contains(el)),
    top: box.top,
    bottom: box.bottom,
    barTop: pinned ? pinned.top : null,
    hidden: meets && !(bar && bar.contains(el)),
    offscreen: box.bottom <= 0 || box.top >= innerHeight,
  };
}""".replace("EDGE", str(EDGE_PX))
# What the style sheet keeps between a control it has scrolled to and the bar: 24 px for the BP button, 8 for
# the button that saves again. The least of it that the tests ask for is a little under that.
AIR_PX = {"bp-fix-open": 20}
# How far the bar is made to reach over a control, or a control to sit under the bar's top edge, in the tests
# that start from a control that is behind the bar.
BEHIND_PX = 10
# The bar made taller than any guess: the two buttons in it grow, as they do when the text is larger.
INFLATE_BAR_JS = """() => {
  const sheet = document.styleSheets[0];
  sheet.insertRule('#confirm-button, #open-items { min-height: 150px !important; }', sheet.cssRules.length);
}"""


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)
    return page


def focused(page: Page) -> dict[str, Any] | None:
    found: dict[str, Any] | None = page.evaluate(FOCUS_JS)
    return found


def settled(page: Page) -> None:
    """Waits until the page has stopped scrolling: the same scroll position for four reads, 40 ms apart.

    The browser scrolls a focused control into view with an animation, so a box read a few milliseconds
    after the key press can still be on its way (and is, when the machine is busy)."""
    page.evaluate(
        """() => new Promise((resolve) => {
          let last = scrollY;
          let calm = 0;
          const read = () => {
            if (scrollY === last) calm += 1;
            else { calm = 0; last = scrollY; }
            if (calm >= 4) resolve(true);
            else setTimeout(read, 40);
          };
          setTimeout(read, 40);
        })"""
    )


def walk(page: Page, key: str) -> list[dict[str, Any]]:
    """Presses `key` until the focus is back where it began or MAX_TABS is reached."""
    seen: list[dict[str, Any]] = []
    for _ in range(MAX_TABS):
        page.keyboard.press(key)
        settled(page)
        now = focused(page)
        if now is None:
            break
        if seen and now["key"] == seen[0]["key"]:
            break
        seen.append(now)
    return seen


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_tab_never_lands_behind_the_pinned_bar(open_ui, base_url, width, height):
    page = open_draft(open_ui, base_url, width, height)
    forward = walk(page, "Tab")
    assert len(forward) >= 8, f"Tab reached only {[s['id'] for s in forward]}"
    backward = walk(page, "Shift+Tab")
    assert len(backward) >= 8
    for step in forward + backward:
        assert not step["hidden"], (
            f"at {width}x{height} {step['id']} has the focus at {step['top']:.0f}-"
            f"{step['bottom']:.0f}px, behind the bar that starts at {step['barTop']:.0f}px"
        )
        assert not step["offscreen"], f"{step['id']} has the focus and is out of the window"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_room_kept_for_the_bar_is_the_height_the_bar_really_has(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    page.evaluate(INFLATE_BAR_JS)
    page.wait_for_timeout(SETTLE_MS)
    bar = page.locator("#decision-bar").bounding_box()
    assert bar is not None
    page.evaluate("window.scrollTo(0, 0)")
    page.locator("#bp-fix-open").focus()
    page.wait_for_timeout(SETTLE_MS)
    now = focused(page)
    assert now is not None and now["id"] == "bp-fix-open"
    assert not now["hidden"], (
        f"at {width}x{height} the BP button has the focus at {now['top']:.0f}-{now['bottom']:.0f}px, "
        f"behind the bar that starts at {now['barTop']:.0f}px (it is {bar['height']:.0f}px tall)"
    )


# ---- a control that is already behind the bar when it takes the focus ----
#
# Tab from a control above, or focus() from the top of the page, moves a control that is wholly out of the
# window to the middle of it, which is clear of the bar whatever the style sheet says. What the room kept for
# the bar (scroll-margin-bottom, sized from the bar's real height) decides is a control that stands in the
# window but under the bar: the browser must scroll it up, clear of the bar, and not leave it where it is.

# The bar is made as tall as the window below the control (and a little more): from the top of the page the
# control is under it, the way a very large text size does it. The padding is moved until the control is
# BEHIND px under the bar's top edge, whatever else the page does to the numbers on the way.
COVER_WITH_BAR_JS = """(id) => {
  window.scrollTo(0, 0);
  const el = document.getElementById(id);
  const bar = document.getElementById('decision-bar');
  const sheet = document.styleSheets[0];
  const rule = sheet.cssRules[sheet.insertRule('#decision-bar { padding-top: 0px !important; }', sheet.cssRules.length)];
  let padding = 0;
  for (let i = 0; i < 6; i += 1) {
    const short = bar.getBoundingClientRect().top - (el.getBoundingClientRect().top - BEHIND);
    if (short <= 0 && short > -2) break;
    padding = Math.max(0, padding + short);
    rule.style.setProperty('padding-top', padding + 'px', 'important');
  }
}""".replace("BEHIND", str(BEHIND_PX))
UNDER_BAR_JS = """(id) => {
  const box = document.getElementById(id).getBoundingClientRect();
  const bar = document.getElementById('decision-bar').getBoundingClientRect();
  return { top: box.top, bottom: box.bottom, barTop: bar.top, height: innerHeight };
}"""


def refuse_saves(page: Page) -> None:
    """Answers every save with a server error and lets every other request through."""

    def answer(route):
        if route.request.method == "POST":
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": {"code": "db_unavailable"}}),
            )
        else:
            route.continue_()

    page.route("**/api/visits", answer)


def assert_scrolled_clear(page: Page, control: str, width: int, height: int) -> None:
    box = page.evaluate(UNDER_BAR_JS, control)
    where = f"at {width}x{height} #{control}"
    assert box["barTop"] <= box["top"] < box["height"], (
        f"the test did not put {where} under the bar: it is at {box['top']:.0f}-{box['bottom']:.0f}px "
        f"and the bar starts at {box['barTop']:.0f}px"
    )
    page.locator(f"#{control}").focus()
    page.wait_for_timeout(SETTLE_MS)
    now = page.evaluate(UNDER_BAR_JS, control)
    air = AIR_PX[control]
    assert now["bottom"] <= now["barTop"] - air, (
        f"{where} has the focus at {now['top']:.0f}-{now['bottom']:.0f}px and the bar starts at "
        f"{now['barTop']:.0f}px: it is not clear of it by {air}px"
    )
    assert now["top"] >= 0, f"{where} has the focus above the window ({now['top']:.0f}px)"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_bp_button_under_the_bar_is_scrolled_clear_of_it_when_it_takes_the_focus(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    page.evaluate(COVER_WITH_BAR_JS, "bp-fix-open")
    page.wait_for_timeout(SETTLE_MS)
    assert_scrolled_clear(page, "bp-fix-open", width, height)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_save_again_button_stands_in_the_bar_and_takes_the_focus_where_it_is(
    open_ui, base_url, width, height
):
    """The button that tries a failed save again is part of the pinned bar now, so it can never be under it:
    it takes the focus in the window, and the page does not move for it."""
    page = open_draft(open_ui, base_url, width, height)
    refuse_saves(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#save-retry")).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    scroll = page.evaluate("() => scrollY")
    page.locator("#save-retry").focus()
    settled(page)
    now = focused(page)
    assert now is not None and now["id"] == "save-retry"
    assert now["inBar"], "the button is not in the pinned bar"
    assert not now["offscreen"], f"at {width}x{height} the button is out of the window: {now}"
    assert page.evaluate("() => scrollY") == scroll, (
        "the page moved for a button that is already in view"
    )
