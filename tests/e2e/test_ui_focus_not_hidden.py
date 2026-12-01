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

import re
from typing import Any

import pytest
from playwright.sync_api import Page, expect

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
# The bar made taller than any guess: the two buttons in it grow, as they do when the text is larger.
INFLATE_BAR_JS = """() => {
  const sheet = document.styleSheets[0];
  sheet.insertRule('#confirm-button, #open-items { min-height: 150px !important; }', sheet.cssRules.length);
}"""


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_function("document.body.dataset.state !== 'booting'")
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


def walk(page: Page, key: str) -> list[dict[str, Any]]:
    """Presses `key` until the focus is back where it began or MAX_TABS is reached."""
    seen: list[dict[str, Any]] = []
    for _ in range(MAX_TABS):
        page.keyboard.press(key)
        page.wait_for_timeout(30)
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
