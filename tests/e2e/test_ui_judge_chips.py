"""The calm date chips in a real browser (lane R7 tier P1, R7-6): only the overdue chip stays amber.

ui.js tags the overdue date chip `data-kind="overdue"` and every other date chip `data-kind="due"`; judge.css
draws a `due` chip with the page fill, the neutral edge and the text colour, and nothing else. This file asks
the browser what that comes to: the chip boxes are the boxes they were with the sheet off, the overdue chip is
still the amber of `styles.css`, the calm chip reads at 4.5 to 1 or better, and the done and the danger chip
look as they did. It runs in the light and the dark theme.

It was written in a silent lane (no browser at all): it was collected, not run. It uses no microphone, no sample
voice and no sound. The probe chips are made here, in the page, with the same class and `data-kind` that ui.js
writes (textContent and dataset only, so the strict policy is not touched); every household of the list
is judged from DATA, never from its own chip: the roster's `due` day counts and the visits that `/api/visits`
holds say which chips it must wear, so a household with a missing chip fails, and the case passes on a clean
volume and on one that earlier tests wrote visits to. The name sorts after `test_ui_contract.py` for the reason in the neighbours: the
session browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast
from tests.helpers.page_waits import wait_until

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
VISITS_PATH = "/api/visits"  # the list of saved visits the page itself reads (GET)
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
# Every household the list drew, with the chips it wears (none of the probes): the data-id of the `li`, and per chip
# the kind ui.js wrote, the words and the colours. A household with no chip comes back with an empty list.
REAL_JS = """() => Array.from(document.querySelectorAll('#household-list li[data-id]')).map((li) => ({
  id: li.dataset.id,
  chips: Array.from(li.querySelectorAll('.chip:not([data-probe])')).map((chip) => {
    const s = getComputedStyle(chip);
    return { kind: chip.dataset.kind, text: chip.textContent, colours: [s.borderTopColor, s.backgroundColor, s.color] };
  }),
}))"""
# Today as the page reckons it (app.js `todayIso`: India's calendar day): a visit is saved today only when its
# `visit_date` is this string.
TODAY_JS = "() => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())"
# The three colours each chip kind wears, by kind.
CHIP_COLOURS = {"due": CALM, "overdue": AMBER, "done": DONE, "danger": DANGER}


def open_page(open_ui: Any, base_url: str, width: int, height: int, theme: str) -> Page:
    """The idle page at a size, light or dark (the theme is chosen before the page loads, as a worker would)."""
    init = "localStorage.setItem('bd-theme', 'dark')" if theme == "dark" else None
    page: Page = open_ui(base_url, init=init).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]").first).to_be_visible()
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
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


def saved_today(visits: list[dict[str, Any]], today: str) -> tuple[set[str], set[str]]:
    """The households with a visit saved today and, among them, those whose visit carried a danger sign.

    This is the page's own rule (`renderHouseholdList` in app.js): a visit counts when its `visit_date` is today's
    date in India. A visit of an earlier day does not turn a date chip into a done chip.
    """
    todays = [visit for visit in visits if visit.get("visit_date") == today]
    saved = {visit["beneficiary_id"] for visit in todays}
    danger = {
        visit["beneficiary_id"]
        for visit in todays
        if isinstance(visit.get("danger"), list) and visit["danger"]
    }
    return saved, danger


def expected_kinds(household: str, saved: set[str], danger: set[str]) -> list[str]:
    """The chip kinds a household must wear, from the roster and the visits alone (ui.js `dueChips`).

    A saved household wears the done chip, and the danger chip too when its visit carried a danger sign; any other
    household wears one date chip (`overdue` for a negative day count, `due` otherwise) if the roster gives it a
    `due` count, and no chip at all if it does not.
    """
    if household in saved:
        return ["done", "danger"] if household in danger else ["done"]
    if household not in ROSTER_DUE:
        return []
    return ["overdue" if ROSTER_DUE[household] < 0 else "due"]


def evidence_line(judged: list[tuple[str, list[str]]], saved: set[str]) -> str:
    """One line of what was judged: each household with the kinds it must wear, and who was saved today."""
    kinds = ", ".join(f"{household}={'+'.join(want) or 'none'}" for household, want in judged)
    return f"judged {len(judged)}: {kinds}; saved today: {', '.join(sorted(saved)) or 'none'}"


def check_chip(
    household: str, chip: dict[str, Any], palette: dict[str, str], evidence: str
) -> None:
    """One drawn chip: the colours of its kind and the words of its kind (a date chip also says its day)."""
    kind, text = chip["kind"], chip["text"].strip()
    assert kind in CHIP_COLOURS, (household, chip, evidence)
    assert chip["colours"] == colours_of(palette, CHIP_COLOURS[kind]), (household, chip, evidence)
    if kind != "due":
        assert text == WORDS[kind], (household, chip, evidence)
        return
    assert text, (household, chip, evidence)
    assert text != WORDS["overdue"], (household, chip, evidence)
    fixed = {0: HI["due.today"], 1: HI["due.tomorrow"], 2: HI["due.day_after"]}.get(
        ROSTER_DUE[household]
    )
    assert fixed is None or text == fixed, (household, ROSTER_DUE[household], chip, evidence)


def judge_households(
    rows: list[dict[str, Any]], palette: dict[str, str], saved: set[str], danger: set[str]
) -> list[tuple[str, list[str]]]:
    """Judge EVERY household from data: none is skipped, a missing chip fails, a stray chip fails.

    `rows` is what REAL_JS returned: one entry per `li[data-id]`, each with the chips it wears. Every roster
    household with a `due` count must be listed, so a household the list lost is a failure too.
    """
    drawn = {row["id"]: row["chips"] for row in rows}
    assert len(drawn) == len(rows), f"a household is listed twice: {[row['id'] for row in rows]}"
    missing = sorted(set(ROSTER_DUE) - set(drawn))
    assert not missing, f"roster households with a date are not in the list: {missing}"
    judged: list[tuple[str, list[str]]] = []
    for household in sorted(drawn):
        want = expected_kinds(household, saved, danger)
        got = sorted(chip["kind"] for chip in drawn[household])
        evidence = evidence_line([*judged, (household, want)], saved)
        assert got == sorted(want), (
            f"{household} wears {got}, its data asks for {sorted(want)}",
            drawn[household],
            evidence,
        )
        for chip in drawn[household]:
            check_chip(household, chip, palette, evidence)
        judged.append((household, want))
    return judged


@pytest.mark.parametrize("theme", THEMES)
def test_the_chips_the_household_list_drew_follow_their_kind(open_ui, base_url, theme):
    """Every household is judged from DATA, never from the chip it drew: none is skipped, a missing chip fails.

    Which households are saved comes from the server: the visits that `GET /api/visits` holds (read with
    `page.request`, the page's own list) whose `visit_date` is today in India, the page's own rule. The roster
    (`beneficiaries.json`, the `due` day counts) says the rest. Then, for every household the list drew:
    a saved one wears the done chip (and the danger chip when its visit carried a danger sign); an unsaved one in
    the roster wears EXACTLY ONE date chip, `overdue` and amber with the words of `due.overdue` for a negative
    day count, `due` and calm otherwise; one with no `due` count wears no date chip. Every roster household with
    a date must be listed at all. The case holds on a clean volume and on one that earlier tests saved visits to.
    The evidence line (the households judged and the kinds each must wear) is in every failure message and is
    printed, so `-rP` shows it.
    """
    page = open_page(open_ui, base_url, 1280, 720, theme)
    palette = tokens(page)
    today: str = page.evaluate(TODAY_JS)
    response = page.request.get(base_url + VISITS_PATH)
    assert response.ok, (VISITS_PATH, response.status, response.text())
    saved, danger = saved_today(response.json(), today)
    judged = judge_households(page.evaluate(REAL_JS), palette, saved, danger)
    evidence = evidence_line(judged, saved)
    assert judged, f"nothing was judged: every household was skipped ({evidence})"
    assert any(want for _, want in judged), f"no household was asked for a chip ({evidence})"
    print(f"chips judged ({theme}, {today}): {evidence}")
