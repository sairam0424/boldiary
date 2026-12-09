"""The calm date chips in a real browser (lane R7 tier P1, R7-6): only the overdue chip stays amber.

ui.js tags the overdue date chip `data-kind="overdue"` and every other date chip `data-kind="due"`; judge.css
draws a `due` chip with the page fill, the neutral edge and the text colour, and nothing else. This file asks
the browser what that comes to: the chip boxes are the boxes they were with the sheet off, the overdue chip is
still the amber of `styles.css`, the calm chip reads at 4.5 to 1 or better, and the done and the danger chip
look as they did. It runs in the light and the dark theme.

It was written in a silent lane (no browser at all): it was collected, not run. It uses no microphone, no sample
voice and no sound. The probe chips are made here, in the page, with the same class and `data-kind` that ui.js
writes (textContent and dataset only, so the strict policy is not touched); the real chips of the household
list are read as they come and judged against the roster household by household
(never by counting chips: an earlier test may have saved a visit on the shared server). The name sorts after `test_ui_contract.py` for the reason in the neighbours: the
session browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast

pytestmark = pytest.mark.e2e

REPO = Path(__file__).resolve().parents[2]
HI = json.loads((REPO / "app/static/i18n/hi.json").read_text(encoding="utf-8"))
# The demo roster by household id: a household with a `due` day count gets a date chip (unless a visit was saved
# for it), a negative count is overdue.
ROSTER_DUE = {
    row["id"]: row["due"]
    for row in json.loads(
        (REPO / "app/domain/data/beneficiaries.json").read_text(encoding="utf-8")
    )["households"]
    if row.get("due") is not None
}
SAVED_KINDS = ("done", "danger")  # the chips of a household that has a visit saved today
SETTLE_MS = 500
MOVED_PX = 0.5
LABEL_FLOOR = 4.5
THEMES = ["light", "dark"]
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(390, 844, id="390x844"),
]
KINDS = ("due", "overdue", "done", "danger")
# The words each kind wears on the page: the date chips say a date, the others say their own word.
WORDS = {
    "due": HI["due.tomorrow"],
    "overdue": HI["due.overdue"],
    "done": HI["household.done"],
    "danger": HI["chip.danger"],
}
# The three colours of each chip kind, as the tokens that styles.css and judge.css draw them with.
AMBER = ("--amber-border", "--amber-bg", "--amber-fg")
CALM = ("--edge", "--bg", "--fg")
DONE = ("--ok", "--bg", "--ok-ink")
DANGER = ("--danger-edge", "--danger-bg", "--danger-ink")
TOKEN_NAMES = sorted({*AMBER, *CALM, *DONE, *DANGER})
# The sheet off: the link disabled and the two strips taken out (a bare list would push the page around).
SHEET_OFF_JS = """() => {
  document.querySelector('link[href="/static/judge.css"]').disabled = true;
  document.querySelectorAll('.steps').forEach((strip) => strip.remove());
}"""
# What the colour tokens are in the theme that is on (a probe through the style object, which the policy allows).
TOKENS_JS = """(names) => {
  const probe = document.createElement('i');
  document.body.append(probe);
  const found = {};
  for (const name of names) { probe.style.color = 'var(' + name + ')'; found[name] = getComputedStyle(probe).color; }
  probe.remove();
  return found;
}"""
# One chip of each kind appended to the first household card, then measured: the box (left and top from the
# card's own corner, so a card that moves does not count), the border width and the three computed colours.
PROBE_JS = """(words) => {
  const host = document.querySelector('#household-list li[data-id] button');
  if (!host.querySelector('[data-probe]')) {
    for (const [kind, text] of Object.entries(words)) {
      const chip = document.createElement('span');
      chip.className = 'chip';
      chip.dataset.kind = kind;
      chip.dataset.probe = kind;
      chip.textContent = text;
      host.append(chip);
    }
  }
  const origin = host.getBoundingClientRect();
  const found = {};
  for (const chip of host.querySelectorAll('[data-probe]')) {
    const r = chip.getBoundingClientRect();
    const s = getComputedStyle(chip);
    found[chip.dataset.probe] = {
      box: [r.left - origin.left, r.top - origin.top, r.width, r.height],
      borderWidth: s.borderTopWidth,
      colours: [s.borderTopColor, s.backgroundColor, s.color],
    };
  }
  return found;
}"""
# The chips the household list drew itself (none of the probes): the household, the kind ui.js wrote, the words, the colours.
REAL_JS = """() => Array.from(document.querySelectorAll('#household-list li[data-id] .chip:not([data-probe])')).map((chip) => {
  const s = getComputedStyle(chip);
  return { id: chip.closest('li[data-id]').dataset.id, kind: chip.dataset.kind, text: chip.textContent, colours: [s.borderTopColor, s.backgroundColor, s.color] };
})"""


def open_page(open_ui: Any, base_url: str, width: int, height: int, theme: str) -> Page:
    """The idle page at a size, light or dark (the theme is chosen before the page loads, as a worker would)."""
    init = "localStorage.setItem('bd-theme', 'dark')" if theme == "dark" else None
    page: Page = open_ui(base_url, init=init).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]").first).to_be_visible()
    page.wait_for_function("document.body.dataset.state !== 'booting'")
    page.wait_for_timeout(SETTLE_MS)
    return page


def tokens(page: Page) -> dict[str, str]:
    found: dict[str, str] = page.evaluate(TOKENS_JS, TOKEN_NAMES)
    return found


def probe(page: Page) -> dict[str, Any]:
    found: dict[str, Any] = page.evaluate(PROBE_JS, WORDS)
    assert set(found) == set(KINDS), found
    return found


def colours_of(palette: dict[str, str], names: tuple[str, str, str]) -> list[str]:
    return [palette[name] for name in names]


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_chip_boxes_are_the_same_with_the_sheet_off_and_on(
    open_ui, base_url, width, height, theme
):
    page = open_page(open_ui, base_url, width, height, theme)
    on = probe(page)
    page.evaluate(SHEET_OFF_JS)
    page.wait_for_timeout(SETTLE_MS)
    off = probe(page)
    for kind in KINDS:
        deltas = [abs(a - b) for a, b in zip(on[kind]["box"], off[kind]["box"], strict=True)]
        assert max(deltas) <= MOVED_PX, (kind, on[kind]["box"], off[kind]["box"])
        assert on[kind]["borderWidth"] == off[kind]["borderWidth"], kind


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("width", "height"), SIZES)
def test_only_the_overdue_chip_is_amber_and_the_due_chip_is_calm(
    open_ui, base_url, width, height, theme
):
    page = open_page(open_ui, base_url, width, height, theme)
    palette = tokens(page)
    found = probe(page)
    assert found["overdue"]["colours"] == colours_of(palette, AMBER), "overdue stays amber"
    assert found["due"]["colours"] == colours_of(palette, CALM), "a due chip is neutral"
    _, fill, ink = found["due"]["colours"]
    assert contrast(ink, fill) >= LABEL_FLOOR, found["due"]["colours"]
    assert found["due"]["colours"] != found["overdue"]["colours"]


@pytest.mark.parametrize("theme", THEMES)
def test_the_done_and_the_danger_chip_look_as_they_did_and_the_sheet_is_what_calms_due(
    open_ui, base_url, theme
):
    page = open_page(open_ui, base_url, 1280, 720, theme)
    palette = tokens(page)
    on = probe(page)
    page.evaluate(SHEET_OFF_JS)
    page.wait_for_timeout(SETTLE_MS)
    off = probe(page)
    for kind in ("overdue", "done", "danger"):
        assert on[kind]["colours"] == off[kind]["colours"], f"{kind}: the sheet changed it"
    assert on["done"]["colours"] == colours_of(palette, DONE)
    assert on["danger"]["colours"] == colours_of(palette, DANGER)
    assert off["due"]["colours"] == colours_of(palette, AMBER), "without the sheet it is amber"
    assert on["due"]["colours"] == colours_of(palette, CALM), "with the sheet it is calm"


@pytest.mark.parametrize("theme", THEMES)
def test_the_chips_the_household_list_drew_follow_their_kind(open_ui, base_url, theme):
    """Each household's chip is judged against the roster's own `due` count, whatever the store holds.

    The test runs on the session server that earlier tests have written visits to, so it never counts chips:
    a household whose chip is `done` or `danger` has a saved visit and is skipped (those two kinds are checked
    below by their colours alone); every other household must wear one date chip, `overdue` and amber with the
    words of `due.overdue` when its roster day count is negative, `due` and calm otherwise.
    """
    page = open_page(open_ui, base_url, 1280, 720, theme)
    palette = tokens(page)
    real = page.evaluate(REAL_JS)
    assert real, "at least one household drew a chip"
    by_household: dict[str, list[dict[str, Any]]] = {}
    for chip in real:
        by_household.setdefault(chip["id"], []).append(chip)
    for household, chips in by_household.items():
        if any(chip["kind"] in SAVED_KINDS for chip in chips):
            continue  # a visit saved by an earlier test: the roster's date no longer shows
        assert household in ROSTER_DUE, (
            f"{household} drew a date chip but has no `due` in the roster"
        )
        assert len(chips) == 1, (household, chips)
        (chip,) = chips
        if ROSTER_DUE[household] < 0:
            assert chip["kind"] == "overdue", (household, ROSTER_DUE[household], chip)
            assert chip["text"].strip() == HI["due.overdue"], (household, chip)
            assert chip["colours"] == colours_of(palette, AMBER), (household, chip)
        else:
            assert chip["kind"] == "due", (household, ROSTER_DUE[household], chip)
            assert chip["text"].strip() != HI["due.overdue"], (household, chip)
            assert chip["colours"] == colours_of(palette, CALM), (household, chip)
    want = {
        "due": colours_of(palette, CALM),
        "overdue": colours_of(palette, AMBER),
        "done": colours_of(palette, DONE),
        "danger": colours_of(palette, DANGER),
    }
    for chip in real:
        assert chip["kind"] in want, chip
        assert chip["colours"] == want[chip["kind"]], chip
