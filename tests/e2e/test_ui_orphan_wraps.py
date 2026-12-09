"""A number is never split across lines, and a date in brackets never leaves a short word alone.

The BP "150/100" and the heard "150 / 100" stay on one line wherever they stand (the value, the heard words,
a danger chip, a saved row, the preview in the BP panel); the date in brackets ("आज (बुध 2 दिसं)", read from
the page, so it holds on any day) stays whole at a phone width. Checked by the boxes of the words in a real browser at 390 and 320 px, with chips made long enough to
break at every point of the line. Typed flow only: it needs no speech engine.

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
SETTLE_MS = 700
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
BRACKETED = re.compile(r"\([^)]*\)")
PAIR = "150 / 100"
LONG_CHIP_REPEATS = range(1, 10)
SIZES = [pytest.param(390, 844, id="390x844"), pytest.param(320, 568, id="320x568")]

# The lines a piece of text inside the elements that match `selector` sits on (the distinct tops of its
# client rects); one number per match.
LINES_OF_JS = """([selector, needle]) => {
  const found = [];
  for (const el of document.querySelectorAll(selector)) {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const at = node.data.indexOf(needle);
      if (at < 0) continue;
      const range = document.createRange();
      range.setStart(node, at);
      range.setEnd(node, at + needle.length);
      const tops = new Set([...range.getClientRects()].filter((r) => r.width > 1).map((r) => Math.round(r.top / 4)));
      found.push(tops.size);
    }
  }
  return found;
}"""
# The text of one element, read across its child nodes, as the lines it breaks into (one list of words per line).
WORDS_BY_LINE_JS = """(selector) => {
  const el = document.querySelector(selector);
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const lines = new Map();
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const word = /\\S+/g;
    for (let m = word.exec(node.data); m; m = word.exec(node.data)) {
      const range = document.createRange();
      range.setStart(node, m.index);
      range.setEnd(node, m.index + m[0].length);
      const box = range.getClientRects()[0];
      if (!box) continue;
      const key = Math.round(box.top / 4);
      lines.set(key, [...(lines.get(key) || []), m[0]]);
    }
  }
  return [...lines.values()];
}"""
# A danger banner with one red chip whose words are the ones given.
SET_CHIP_JS = """async (quote) => {
  const ui = await import('/static/modules/ui.js');
  const dict = await fetch('/static/i18n/hi.json').then((r) => r.json());
  ui.renderDanger([{ code: 'X', level: 'red', source_quote: quote }], (key) => dict[key] ?? key);
}"""
SET_SAVED_JS = """async (quote) => {
  const ui = await import('/static/modules/ui.js');
  const dict = await fetch('/static/i18n/hi.json').then((r) => r.json());
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
  ui.renderSaved({
    visits: [{
      id: 'wrap-a', beneficiary_id: 'wrap-a', beneficiary_name: 'लक्ष्मी देवी', visit_date: today,
      created_at: today + 'T11:42:00+05:30', corrections: 1, confirmed_via: 'button',
      record: { bp: { value: { sys: 150, dia: 100 } } }, danger: [{ source_quote: quote }],
    }],
    todayIso: today,
    t: (key) => dict[key] ?? key,
  });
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


def lines_of(page: Page, selector: str, needle: str) -> list[int]:
    found: list[int] = page.evaluate(LINES_OF_JS, [selector, needle])
    return found


def date_in_brackets(page: Page) -> str:
    """The date in brackets exactly as the page prints it today: the weekday and the day change every day."""
    text: str = page.evaluate("document.querySelector('#record-visit_date dd').textContent")
    found = BRACKETED.search(text)
    assert found, f"no date in brackets in {text!r}"
    return found.group(0)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_number_pair_in_a_danger_chip_is_never_split(open_ui, base_url, width, height):
    page = open_draft(open_ui, base_url, width, height)
    for repeats in LONG_CHIP_REPEATS:
        page.evaluate(SET_CHIP_JS, "तेज़ सिर " * repeats + "दर्द " + PAIR)
        found = lines_of(page, "#danger-chips li", PAIR)
        assert found == [1], f"at {width}px, after {repeats} repeats, '{PAIR}' is on {found} lines"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_number_pair_in_a_saved_row_is_never_split(open_ui, base_url, width, height):
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    for repeats in LONG_CHIP_REPEATS:
        page.evaluate(SET_SAVED_JS, "तेज़ सिर " * repeats + "दर्द " + PAIR)
        found = lines_of(page, "#saved-list .saved-quote", PAIR)
        assert found == [1], f"at {width}px, after {repeats} repeats, '{PAIR}' is on {found} lines"
    assert lines_of(page, "#saved-list .meta", "150/100") == [1]


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_bp_value_the_heard_words_and_the_preview_are_on_one_line(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()
    assert lines_of(page, "#numfix-preview", "BP") == [1]
    assert page.evaluate("document.querySelector('#numfix-preview').textContent") == "BP –/–"
    assert len(page.evaluate(WORDS_BY_LINE_JS, "#numfix-preview")) == 1, "the empty preview breaks"
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    assert len(page.evaluate(WORDS_BY_LINE_JS, "#numfix-preview")) == 1, "the preview breaks"
    page.locator("#numfix-send").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-source", "correction")
    page.wait_for_timeout(SETTLE_MS)
    assert lines_of(page, "#record-bp dd", "150/100") == [1], "the BP value is split"
    assert lines_of(page, "#record-bp .quote", "150 / 100") == [1], "the heard BP is split"
    assert lines_of(page, "#danger-chips li", "150 / 100") == [1], "the chip of the BP is split"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_date_in_brackets_stays_whole_in_the_record_and_in_a_saved_row(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    date_words = date_in_brackets(page)
    assert lines_of(page, "#record-visit_date dd", date_words) == [1]
    lines: list[list[str]] = page.evaluate(WORDS_BY_LINE_JS, "#record-visit_date dd:not([class])")
    assert len(lines) == 1, f"the date of the visit is on {len(lines)} lines: {lines}"
    page.evaluate(SET_SAVED_JS, "तेज़ सिर दर्द")
    assert lines_of(page, "#saved-list .meta", date_words) == [1]


def test_a_date_in_brackets_leaves_no_single_word_on_a_line_in_a_narrow_column(open_ui, base_url):
    """Three narrow columns (1100 px) are where the date has the least room."""
    page = open_draft(open_ui, base_url, 1100, 800)
    lines: list[list[Any]] = page.evaluate(WORDS_BY_LINE_JS, "#record-visit_date dd:not([class])")
    assert all(len(line) >= 2 for line in lines) or len(lines) == 1, f"a word is alone: {lines}"
    assert not any(line and line[-1] == "(" for line in lines), (
        f"a line ends with a bracket: {lines}"
    )
