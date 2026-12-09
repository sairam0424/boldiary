"""A missing or doubtful BP is the first row under the banner on a small screen, the pinned bar never hides
a word of it, the BP panel never hides the banner, and the corrected row keeps its label and its button.

Below 600 px wide, and at heights up to 560 px (the short landscape view), the BP row is the first of the
record directly under the danger banner whenever it is missing, doubtful or just corrected; from 600 px up
and taller than 560 px the order is the one of the markup. Checked by the boxes of the words, in a real
browser, on the page as the app leaves it (its own scroll). Typed flow only: it needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)

HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 900
EDGE_PX = 0.5
# What the recogniser heard in a real take: the BP is missing and "तेज सिर दर्द" is a danger sign.
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
ROW_ORDER = ["beneficiary", "visit_type", "visit_date", "bp"]
UNDER_BANNER_PX = (
    48  # the gap between the banner and the first row (16 px) and the room for the scroll margin
)
TWO_LINES = 2

FIVE = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(600, 900, id="600x900"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
FIRST = [
    pytest.param(320, 568, id="320x568"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(599, 800, id="599x800"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(700, 560, id="700x560"),
    pytest.param(1280, 540, id="1280x540"),
]
AS_DESIGNED = [
    pytest.param(600, 900, id="600x900"),
    pytest.param(700, 561, id="700x561"),
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(1440, 900, id="1440x900"),
]
NARROW = [pytest.param(w, 568, id=f"{w}x568") for w in (320, 340, 360)]

GEOMETRY_JS = """() => {
  const rect = (el) => {
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, left: r.left, right: r.right };
  };
  const bp = document.getElementById('record-bp');
  const part = (selector) => rect(bp.querySelector(selector));
  const bar = document.getElementById('decision-bar');
  return {
    width: innerWidth,
    height: innerHeight,
    banner: rect(document.getElementById('danger-banner')),
    bar: rect(bar),
    row: rect(bp),
    parts: {
      label: part('dt'),
      value: part('dd:not([class])'),
      hint: part('.hint'),
      button: part('.row-fix'),
    },
    order: [...document.querySelectorAll('#record-rows > div')].map((row) => ({
      id: row.id,
      top: Math.round(row.getBoundingClientRect().top),
      left: Math.round(row.getBoundingClientRect().left),
    })),
  };
}"""
# Every part of the banner a person has to read, with how much of it is in the window and uncovered.
BANNER_PARTS_JS = """() => {
  const banner = document.getElementById('danger-banner');
  const parts = [
    ['title', banner.querySelector('.danger-head strong')],
    ...[...banner.querySelectorAll('#danger-chips li')].map((el, i) => [
      el.dataset.level === 'check' ? 'check-chip' : 'chip' + i,
      el,
    ]),
    ['action', banner.querySelector('[data-i18n="danger.action"]')],
  ];
  return parts.map(([name, el]) => {
    const r = el.getBoundingClientRect();
    const points = [
      [r.left + 2, r.top + 2],
      [r.right - 2, r.top + 2],
      [r.left + 2, r.bottom - 2],
      [r.right - 2, r.bottom - 2],
      [(r.left + r.right) / 2, (r.top + r.bottom) / 2],
    ];
    const covered = points.filter(([x, y]) => {
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return true;
      const hit = document.elementFromPoint(x, y);
      return !hit || !banner.contains(hit);
    }).length;
    return {
      name,
      top: r.top,
      bottom: r.bottom,
      inside: r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth,
      covered,
    };
  });
}"""
# The lines a piece of text sits on: the distinct tops of its client rects.
LINES_JS = """(selector) => {
  const el = document.querySelector(selector);
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const tops = new Set();
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.data.trim()) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const r of range.getClientRects()) if (r.width > 1) tops.add(Math.round(r.top / 4));
  }
  return tops.size;
}"""
# The label of the BP row, its chip and its button: does the label's text run under either of them?
LABEL_JS = """() => {
  const row = document.getElementById('record-bp');
  const label = row.querySelector('dt');
  const range = document.createRange();
  range.selectNodeContents(label);
  const words = [...range.getClientRects()].filter((r) => r.width > 1);
  const meets = (a, b) =>
    Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
    Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
  const others = ['.source', '.row-fix']
    .map((selector) => row.querySelector(selector))
    .filter((el) => el && getComputedStyle(el).visibility !== 'hidden');
  const under = others.filter((el) => words.some((w) => meets(w, el.getBoundingClientRect())));
  const rowBox = row.getBoundingClientRect();
  return {
    words: words.length,
    under: under.map((el) => el.className),
    clipped: label.scrollWidth > label.clientWidth + 1,
    outside: words.some((w) => w.left < rowBox.left || w.right > rowBox.right),
  };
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
    expect(page.locator("#record-bp")).to_have_attribute("data-status", "amber")
    page.wait_for_timeout(SETTLE_MS)
    return page


def fix_bp(page: Page, upper: str = "150", lower: str = "100") -> None:
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill(upper)
    page.locator("#numfix-dia").fill(lower)
    page.locator("#numfix-send").click()
    expect(page.locator("#numeric-fix")).to_be_hidden()
    expect(page.locator("#record-bp")).to_have_attribute("data-source", "correction")
    page.wait_for_timeout(SETTLE_MS)


def geometry(page: Page) -> dict[str, Any]:
    found: dict[str, Any] = page.evaluate(GEOMETRY_JS)
    return found


def banner_parts(page: Page) -> dict[str, dict[str, Any]]:
    found: list[dict[str, Any]] = page.evaluate(BANNER_PARTS_JS)
    return {part["name"]: part for part in found}


def apart(box: dict[str, float], bar: dict[str, float]) -> bool:
    """True when the box does not touch the bar: it ends above it, or it is beside it."""
    return (
        box["bottom"] <= bar["top"] + EDGE_PX
        or box["right"] <= bar["left"] + EDGE_PX
        or box["left"] >= bar["right"] - EDGE_PX
    )


# ---- R2-2: the BP row first, on a small screen ----


@pytest.mark.parametrize(("width", "height"), FIRST)
def test_a_missing_bp_is_the_first_row_under_the_banner_on_a_small_screen(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    found = geometry(page)
    first = min(found["order"], key=lambda row: (row["top"], row["left"]))
    assert first["id"] == "record-bp", f"the first row is {first['id']}: {found['order']}"
    gap = found["row"]["top"] - found["banner"]["bottom"]
    assert 0 <= gap <= UNDER_BANNER_PX, f"the BP row is {gap:.0f}px under the banner"
    markup_order = page.evaluate(
        "[...document.querySelectorAll('#record-rows > div')].map((r) => r.id)"
    )
    assert markup_order[:4] == [f"record-{key}" for key in ROW_ORDER], "the markup keeps its order"


@pytest.mark.parametrize(("width", "height"), AS_DESIGNED)
def test_from_600px_up_and_taller_than_560px_the_rows_keep_the_order_of_the_markup(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    found = geometry(page)
    first = min(found["order"], key=lambda row: (row["top"], row["left"]))
    assert first["id"] == "record-beneficiary", f"the first row is {first['id']}"


def test_the_corrected_row_stays_where_it_was_fixed_on_a_phone(open_ui, base_url):
    page = open_draft(open_ui, base_url, 390, 844)
    fix_bp(page)
    found = geometry(page)
    first = min(found["order"], key=lambda row: (row["top"], row["left"]))
    assert first["id"] == "record-bp", "the row jumped away from the banner when it was corrected"


def test_a_heard_bp_keeps_its_place_on_a_phone(open_ui, base_url):
    page = open_ui(base_url).page
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.locator("#typed-input").fill("लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ बीस बटा अस्सी है।")
    page.locator("#typed-submit").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "120/80")
    expect(page.locator("#record-bp")).to_have_attribute("data-status", "ok")
    first = min(geometry(page)["order"], key=lambda row: (row["top"], row["left"]))
    assert first["id"] == "record-beneficiary", "a BP that was heard and is not in doubt moved up"


def test_the_keyboard_and_a_screen_reader_follow_the_eye_to_the_bp_row(open_ui, base_url):
    """`reading-flow` makes the focus order and the accessibility tree follow the order the rows are drawn
    in (a browser that does not know it keeps the order of the markup, where the BP button is still the
    first control of the card, since it is the only one in the rows)."""
    page = open_draft(open_ui, base_url, 390, 844)
    page.locator("#record-heading").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "bp-fix-open"
    cdp = page.context.new_cdp_session(page)
    cdp.send("Accessibility.enable")
    nodes: list[dict[str, Any]] = cdp.send("Accessibility.getFullAXTree")["nodes"]
    terms = [
        node["name"]["value"]
        for node in nodes
        if node.get("role", {}).get("value") == "term" and node.get("name")
    ]
    labels = [HI[f"field.{key}"] for key in ("bp", "beneficiary", "visit_type", "visit_date")]
    assert [term for term in terms if term in labels] == labels, (
        "the rows are read in another order"
    )


# ---- R2-3: the pinned bar hides no word of the BP row ----


@pytest.mark.parametrize(("width", "height"), FIVE)
def test_the_pinned_bar_hides_no_word_of_the_bp_row_in_a_draft(open_ui, base_url, width, height):
    page = open_draft(open_ui, base_url, width, height)
    found = geometry(page)
    bar = found["bar"]
    assert bar is not None
    for name, box in [("row", found["row"]), *found["parts"].items()]:
        assert box is not None, f"the BP row has no {name}"
        assert box["top"] >= -EDGE_PX, f"the {name} is above the window"
        assert apart(box, bar), (
            f"at {width}x{height} the {name} ends at {box['bottom']:.0f}px; the bar starts at "
            f"{bar['top']:.0f}px"
        )


TITLE_AND_ROW = [
    *FIVE,
    pytest.param(360, 640, id="360x640"),
    pytest.param(360, 568, id="360x568"),
    pytest.param(390, 600, id="390x600"),
]


@pytest.mark.parametrize(("width", "height"), TITLE_AND_ROW)
def test_the_banner_title_and_the_whole_bp_row_are_on_screen_together_in_a_draft(
    open_ui, base_url, width, height
):
    """The red title is the main alarm word: the room the BP row needs above the bar must not cost it."""
    page = open_draft(open_ui, base_url, width, height)
    title = banner_parts(page)["title"]
    assert title["inside"], (
        f"at {width}x{height} the banner's title is at {title['top']:.0f}-{title['bottom']:.0f}px "
        f"in a window {height}px tall"
    )
    assert title["covered"] == 0, f"at {width}x{height} something covers the banner's title"
    found = geometry(page)
    bar = found["bar"]
    for name, box in [("row", found["row"]), *found["parts"].items()]:
        assert apart(box, bar), (
            f"at {width}x{height} the BP {name} ends at {box['bottom']:.0f}px; the bar starts at "
            f"{bar['top']:.0f}px"
        )


# ---- R2-4: the BP panel never hides the banner ----


@pytest.mark.parametrize(("width", "height"), FIVE)
def test_the_bp_panel_leaves_the_banner_title_chips_and_action_line_in_view(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    parts = banner_parts(page)
    small = (width, height) == (320, 568)
    wanted = ["title", "chip0"] if small else list(parts)
    for name in wanted:
        part = parts[name]
        assert part["inside"], (
            f"at {width}x{height} the banner's {name} is out of the window: {part}"
        )
        assert part["covered"] == 0, f"at {width}x{height} the panel covers the banner's {name}"


@pytest.mark.parametrize(("width", "height"), [(390, 844), (320, 568)])
def test_after_a_bp_fix_the_banner_and_the_corrected_row_are_on_screen(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    fix_bp(page)
    parts = banner_parts(page)
    assert "check-chip" in parts, "the new check chip is not in the banner"
    found = geometry(page)
    value = found["parts"]["value"]
    if (width, height) == (320, 568):
        for name in ("title", "check-chip"):
            assert parts[name]["inside"], f"the banner's {name} is out of the window: {parts[name]}"
        assert found["row"]["top"] < found["bar"]["top"] - 24, "the corrected row is not in view"
        return
    for name, part in parts.items():
        assert part["inside"], f"the banner's {name} is out of the window: {part}"
    assert value["top"] >= 0 and value["bottom"] <= found["bar"]["top"] + EDGE_PX, (
        f"the corrected value is {value} and the bar starts at {found['bar']['top']:.0f}px"
    )


# ---- R2-5: the corrected row at 320 px ----


@pytest.mark.parametrize(("width", "height"), NARROW)
def test_the_label_is_never_hidden_and_the_button_has_two_lines_at_most(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    for step in ("draft", "bp_panel", "bp_fixed"):
        if step == "bp_panel":
            page.locator("#bp-fix-open").click()
            expect(page.locator("#numeric-fix")).to_be_visible()
        elif step == "bp_fixed":
            page.locator("#numfix-sys").fill("150")
            page.locator("#numfix-dia").fill("100")
            page.locator("#numfix-send").click()
            expect(page.locator("#record-bp")).to_have_attribute("data-source", "correction")
            page.wait_for_timeout(SETTLE_MS)
        label: dict[str, Any] = page.evaluate(LABEL_JS)
        assert label["words"] >= 1, f"{step}: the label is not drawn"
        assert label["under"] == [], f"{step} at {width}px: the label runs under {label['under']}"
        assert not label["clipped"], f"{step} at {width}px: the label is clipped"
        assert not label["outside"], f"{step} at {width}px: the label leaves its row"
        lines = page.evaluate(LINES_JS, "#record-bp .row-fix")
        assert lines <= TWO_LINES, f"{step} at {width}px: the BP button is {lines} lines tall"
