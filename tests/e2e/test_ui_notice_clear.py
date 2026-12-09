"""The offline notice never covers a word of the page, and showing it moves nothing.

At a phone width the notice used to be drawn over the title and its English line. It now has a slot of its
own that is always there (empty while the line is online), so the page does not move when the notice comes
and goes, and from a tablet up it stands right of the title. Checked from 320 to 1440 px wide, on the idle
page and with a draft open, by the boxes of every word on the page. The offline pill, drawn only while the
line is offline, is left out of the position comparison and checked on its own: it is the one new box in the
flow of the status strip, so what is after that strip may move down by the growth G of the strip (the row the
pill wraps onto at a phone width) and by nothing else, and from 853 px, where the chips share one row, nothing
moves at all. Typed flow only: it needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.ui_geometry import BELOW_PILLS_JS, PILLS_BOTTOM_JS, offline_shift_failures

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
# What the recogniser heard in a real take: the BP is missing and "तेज सिर दर्द" is a danger sign.
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
OVERLAP_PX = 1

IDLE_SIZES = [
    pytest.param(w, 900, id=f"{w}x900")
    for w in (320, 360, 390, 430, 520, 599, 600, 700, 800, 853, 1000, 1280, 1440)
] + [pytest.param(853, 480, id="853x480")]
DRAFT_SIZES = [
    pytest.param(w, h, id=f"{w}x{h}")
    for w, h in ((320, 568), (390, 844), (600, 900), (853, 480), (1280, 720))
]

# Every word on the page that is on screen, outside the notice, whose box meets the notice's box.
COVERED_WORDS_JS = """() => {
  const notice = document.getElementById('net-banner');
  const box = notice.getBoundingClientRect();
  const hits = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.data.trim() || notice.contains(node)) continue;
    const owner = node.parentElement;
    if (!owner || owner.closest('[hidden]') || getComputedStyle(owner).visibility === 'hidden') continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const r of range.getClientRects()) {
      if (r.width < 2 || r.height < 2) continue;
      const across = Math.min(r.right, box.right) - Math.max(r.left, box.left);
      const down = Math.min(r.bottom, box.bottom) - Math.max(r.top, box.top);
      if (across > OVERLAP && down > OVERLAP) hits.push(node.data.trim().slice(0, 40));
    }
  }
  return hits;
}""".replace("OVERLAP", str(OVERLAP_PX))
# Where every element outside the notice and the offline pill is, so the same call before and after
# shows what moved: left, top, whether it is after the status strip and outside it, and a name.
POSITIONS_JS = """() => {
  const notice = document.getElementById('net-banner');
  const pill = document.getElementById('offline-ok');
  const below = BELOW_PILLS;
  return [...document.body.querySelectorAll('*')].map((el) => {
    if (notice.contains(el) || pill.contains(el) || el.getClientRects().length === 0) return null;
    const r = el.getBoundingClientRect();
    return [r.left, r.top, below(el), el.id || el.localName];
  });
}""".replace("BELOW_PILLS", BELOW_PILLS_JS)


def open_idle(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_function("document.body.dataset.state !== 'booting'")
    return page


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_idle(open_ui, base_url, width, height)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    return page


Rows = list[list[Any] | None]


def go_offline_at_the_top(page: Page) -> tuple[Rows, float]:
    """The notice shown the way the page shows it: the browser goes offline. Returns the boxes before and
    the bottom edge of the status strip before."""
    page.evaluate("window.scrollTo(0, 0)")
    pill = page.locator("#offline-ok")
    expect(pill).to_be_hidden()  # online: the pill is not drawn
    before: Rows = page.evaluate(POSITIONS_JS)
    pills_before: float = page.evaluate(PILLS_BOTTOM_JS)
    page.context.set_offline(True)
    expect(page.locator("#net-banner")).to_be_visible()
    expect(pill).to_be_visible()  # offline: it is, and it is the one new box in the flow
    return before, pills_before


def assert_clear(page: Page, before_offline: tuple[Rows, float]) -> None:
    before, pills_before = before_offline
    notice = page.locator("#net-banner")
    expect(notice).to_have_text(HI["net.offline"])
    expect(page.locator("#offline-ok")).to_have_text(HI["status.offline_ok"])
    assert notice.get_attribute("role") == "status"
    covered = page.evaluate(COVERED_WORDS_JS)
    assert covered == [], f"the offline notice is drawn over: {covered}"
    after: Rows = page.evaluate(POSITIONS_JS)
    growth = page.evaluate(PILLS_BOTTOM_JS) - pills_before  # G
    assert len(before) == len(after)
    moves = [
        (now[3], now[0] - was[0], now[1] - was[1], was[2])
        for was, now in zip(before, after, strict=True)
        if was is not None and now is not None
    ]
    viewport = page.viewport_size
    assert viewport is not None
    failures = offline_shift_failures(moves, growth, viewport["width"])
    assert failures == [], (
        f"the notice and the offline pill moved more than the pill's own row (G = {growth:.1f} px): {failures}"
    )


@pytest.mark.parametrize(("width", "height"), IDLE_SIZES)
def test_the_offline_notice_covers_no_word_and_moves_nothing_on_the_idle_page(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    assert_clear(page, go_offline_at_the_top(page))


@pytest.mark.parametrize(("width", "height"), DRAFT_SIZES)
def test_the_offline_notice_covers_no_word_and_moves_nothing_with_a_draft_open(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    assert_clear(page, go_offline_at_the_top(page))


# ---- air between the notice and the title ----
#
# Not touching a word is the floor; beside the title the notice also keeps some air from the last word of its
# English line. Measured along the line the two share, from the title's words to the notice's left edge.
AIR_BESIDE_TITLE_PX = 16
BESIDE_TITLE_SIZES = [
    pytest.param(w, 900, id=f"{w}x900") for w in (600, 640, 700, 719, 720, 800, 1000, 1280)
]
TITLE_AIR_JS = """() => {
  const notice = document.getElementById('net-banner').getBoundingClientRect();
  const title = document.querySelector('#topbar h1');
  let gap = Infinity;
  for (const el of title.querySelectorAll('span, small')) {
    const range = document.createRange();
    range.selectNodeContents(el);
    for (const r of range.getClientRects()) {
      const shared = Math.min(r.bottom, notice.bottom) - Math.max(r.top, notice.top);
      if (r.width > 1 && shared > 0) gap = Math.min(gap, notice.left - r.right);
    }
  }
  return gap;
}"""


@pytest.mark.parametrize(("width", "height"), BESIDE_TITLE_SIZES)
def test_the_offline_notice_keeps_some_air_from_the_words_of_the_title(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    go_offline_at_the_top(page)
    gap = page.evaluate(TITLE_AIR_JS)
    assert gap >= AIR_BESIDE_TITLE_PX, (
        f"at {width}px the offline notice is {gap:.1f}px from the last word of the title's line"
    )
