"""Borders that identify a card or a control have at least 3 to 1 against what is behind them (WCAG 1.4.11).

`--line` is the pale rule of the page (it is pinned and does not change). `--edge` is the border of cards,
record rows, household buttons, the typed box, inputs, buttons and the pinned bar. The contrast is computed
here from the colours the browser draws, on the idle page, with a draft open, with the BP panel open and
with a saved row, at a phone and at a laptop width. Typed flow only: it needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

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
MIN_RATIO = 3.0
LINE_TOKEN = "#d0d0d0"
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
SIZES = [pytest.param(390, 844, id="390x844"), pytest.param(1280, 720, id="1280x720")]
# Every element whose border says "this is a card" or "this is a control": the scorecard's own list and the
# cards, the status strip, the read-back line and the saved rows.
SELECTORS = (
    'button, input, textarea, select, [role="button"], .chip, #danger-chips li, #error-banner, '
    "#card-alert, #net-banner, #danger-banner, #toast, #record-rows > div, #numeric-fix, [data-kind], "
    "#workbench, #status-zone, #readback-text, #saved-list li, #decision-bar"
)

BORDERS_JS = """(selectors) => {
  const parse = (value) => {
    const m = value.match(/rgba?\\(([^)]+)\\)/);
    if (!m) return null;
    const [r, g, b, a = 1] = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number);
    return { r, g, b, a };
  };
  const light = ({ r, g, b }) => {
    const lin = (v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  };
  const ratio = (a, b) => {
    const [hi, lo] = [light(a), light(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };
  const behind = (el) => {
    for (let e = el.parentElement; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor);
      if (c && c.a >= 0.99) return c;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  };
  const found = [];
  for (const el of document.querySelectorAll(selectors)) {
    if (el.disabled || el.closest('[hidden]') || el.getClientRects().length === 0) continue;
    const style = getComputedStyle(el);
    const back = behind(el);
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
      const kind = style['border' + side + 'Style'];
      const width = parseFloat(style['border' + side + 'Width']);
      const colour = parse(style['border' + side + 'Color']);
      if (!(width >= 1) || kind === 'none' || kind === 'hidden' || !colour || colour.a <= 0.02) continue;
      found.push({
        what: (el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).split(' ')[0] : '')) + ' ' + side.toLowerCase(),
        ratio: Math.round(ratio(colour, back) * 100) / 100,
      });
    }
  }
  return found;
}"""
TOKENS_JS = """() => {
  const root = getComputedStyle(document.documentElement);
  const probe = document.createElement('i');
  document.body.append(probe);
  const colour = (token) => {
    probe.style.color = 'var(' + token + ')';
    return getComputedStyle(probe).color;
  };
  const out = { edge: colour('--edge'), line: colour('--line'), bg: colour('--bg'), canvas: colour('--canvas') };
  probe.remove();
  out.raw = root.getPropertyValue('--line').trim().toLowerCase();
  return out;
}"""
SAVED_ROW_JS = """async () => {
  const ui = await import('/static/modules/ui.js');
  const dict = await fetch('/static/i18n/hi.json').then((r) => r.json());
  const t = (key) => dict[key] === undefined ? key : dict[key];
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
  ui.renderSaved({
    visits: [{
      id: 'edge-a', beneficiary_id: 'edge-a', beneficiary_name: 'लक्ष्मी देवी', visit_date: today,
      created_at: today + 'T11:42:00+05:30', corrections: 1, confirmed_via: 'button',
      record: { bp: null }, danger: [{ source_quote: 'तेज सिर दर्द' }],
    }],
    todayIso: today,
    t,
  });
}"""


def rgb(text: str) -> tuple[int, int, int]:
    match = re.search(r"rgba?\(([^)]+)\)", text)
    assert match, text
    red, green, blue = (float(part) for part in re.split(r"[ ,/]+", match[1].strip())[:3])
    return int(red), int(green), int(blue)


def light(colour: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        value_f = value / 255
        return value_f / 12.92 if value_f <= 0.03928 else ((value_f + 0.055) / 1.055) ** 2.4

    red, green, blue = colour
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def contrast(one: tuple[int, int, int], other: tuple[int, int, int]) -> float:
    high, low = sorted((light(one), light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def open_page(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    return page


def draft(page: Page) -> None:
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)


def weak_borders(page: Page) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = page.evaluate(BORDERS_JS, SELECTORS)
    return [item for item in found if item["ratio"] < MIN_RATIO]


def test_the_edge_token_is_at_least_3_to_1_on_the_card_and_on_the_page_and_the_line_is_unchanged(
    open_ui, base_url
):
    page = open_page(open_ui, base_url, 390, 844)
    tokens: dict[str, str] = page.evaluate(TOKENS_JS)
    edge = rgb(tokens["edge"])
    assert contrast(edge, rgb(tokens["bg"])) >= MIN_RATIO, "--edge on the white card"
    assert contrast(edge, rgb(tokens["canvas"])) >= MIN_RATIO, "--edge on the page background"
    assert tokens["raw"] == LINE_TOKEN, "--line is pinned and keeps its value"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_no_border_that_identifies_a_card_or_a_control_is_under_3_to_1_on_the_idle_page(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    assert weak_borders(page) == []


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_no_such_border_is_under_3_to_1_with_a_draft_open(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    draft(page)
    assert weak_borders(page) == []


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_no_such_border_is_under_3_to_1_with_the_bp_panel_open(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    draft(page)
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix input").first).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    assert weak_borders(page) == []


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_no_such_border_is_under_3_to_1_on_a_saved_row(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    page.evaluate(SAVED_ROW_JS)
    expect(page.locator("#saved-list li")).to_have_count(1)
    assert weak_borders(page) == []
