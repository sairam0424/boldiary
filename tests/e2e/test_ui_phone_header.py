"""The phone page gets its sample voice and mute out of the main column and has no dead band under the title
(lane R4: R4-5 and R4-7).

Below 600 px "Mute the voice" is a 48 px icon at the right of the title row (its words are still its accessible
name and it still says pressed or not) and "Play a sample voice" is a 48 px button in the status strip next to the
demo chip; both keep their ids and go back to the card of the microphone from 600 px up. At 390x844 the first two
households are whole in the first screen and the mic and the typed box are where they were. In every state where
the title is in view (idle, error, link lost, failed save, saved, draft) the band between the title and the next
block is at most 40 px while the line is online; the offline notice stands at least 8 px clear of the card or the
banner under it, moves nothing, covers no word and never reaches the halo of the mic. The offline pill,
which `showNetwork()` leaves shown when the line is offline, is held shown in both snapshots of the
position comparison, so the notice is all that changes (here it is asserted hidden online, drawn offline
and hidden again; its own appearance is tested in test_ui_judge_pill.py).

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive. Nothing is
saved, so nothing is left in the shared store.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until
from tests.helpers.ui_geometry import COVERED_JS

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
PHONES = [pytest.param(390, 844, id="390x844"), pytest.param(320, 568, id="320x568")]
BAND_MAX_PX = 40
CLEAR_MIN_PX = 8
MOVE_MAX_PX = 1
TARGET_PX = 48
HALO_ABOVE_ORB_PX = 23  # the far ring of the orb reaches 18 px out and 5 px up
STATES = ["idle", "error", "link_lost", "saved", "draft", "save_failed"]

PARTS_JS = """() => {
  const box = (el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height }; };
  const title = document.querySelector('#topbar h1');
  const next = [...document.querySelector('main').children].filter((el) => el.id !== 'topbar' && el.getClientRects().length > 0
    && getComputedStyle(el).display !== 'none')[0];
  const mic = document.getElementById('mic-button');
  const orb = mic.getClientRects().length ? mic.getBoundingClientRect().top + 8 : null;
  const notice = document.getElementById('net-banner');
  return { title: box(title), next: box(next), nextId: next.id, haloTop: orb === null ? null : orb - HALO_ABOVE_ORB,
           notice: notice.hidden ? null : box(notice), windowHeight: innerHeight };
}""".replace("HALO_ABOVE_ORB", str(HALO_ABOVE_ORB_PX))
# The top and left of every drawn element but the offline notice. The offline pill is in the list: it is held
# shown in both snapshots, so it may not move by more than 1 px either.
POSITIONS_JS = """() => [...document.querySelectorAll('body *')].filter((el) => !el.closest('#net-banner') && el.getClientRects().length > 0)
  .map((el) => { const r = el.getBoundingClientRect(); return [el.id || el.localName, r.top, r.left]; })"""
PLACES_JS = """() => ({ mute: document.getElementById('mute-toggle').parentElement.id,
  sample: document.getElementById('sample-button').parentElement.id,
  sampleAfter: document.getElementById('sample-button').previousElementSibling?.id || '' })"""


def open_idle(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.wait_for_timeout(300)
    return page


def open_draft(page: Page) -> None:
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    page.wait_for_timeout(800)


def ui_call(page: Page, call: str) -> None:
    page.evaluate("async () => { const ui = await import('/static/modules/ui.js'); " + call + " }")
    page.wait_for_timeout(200)


def reach(page: Page, state: str) -> None:
    """The state, put on the page the way the app does: its own typed draft, or its own ui.js calls."""
    if state in ("draft", "save_failed"):
        open_draft(page)
    if state == "error":
        ui_call(page, f"ui.showError({json.dumps(HI['status.error'])}, 'error');")
    if state == "link_lost":
        ui_call(page, f"ui.showError({json.dumps(HI['ws.lost'])}, 'error');")
    if state == "saved":
        ui_call(
            page,
            f"ui.showToast({json.dumps(HI['saved.title'] + ': लक्ष्मी देवी')}, setTimeout, clearTimeout, 'ok');",
        )
    if state == "save_failed":
        text = json.dumps(HI["save.failed"])
        ui_call(page, f"ui.showCardAlert({text}, 'error'); ui.showError({text}, 'error');")
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(200)


@pytest.mark.parametrize(("width", "height"), PHONES)
def test_the_mute_switch_is_an_icon_in_the_title_row_with_its_words_as_its_name(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    mute = page.locator("#mute-toggle")
    assert page.evaluate(PLACES_JS)["mute"] == "topbar"
    box = mute.bounding_box()
    title = page.locator("#topbar h1").bounding_box()
    assert box and title
    assert box["width"] >= TARGET_PX and box["height"] >= TARGET_PX, box
    assert box["y"] < title["y"] + title["height"] / 2, "the switch is not in the title row"
    assert box["x"] + box["width"] <= width, "the switch runs out of the window"
    named = page.get_by_role("button", name=re.compile(re.escape(HI["mute.mute"])))
    expect(named).to_have_count(1)
    expect(mute).to_have_attribute("aria-pressed", "false")
    mute.click()
    expect(mute).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_role("button", name=re.compile(re.escape(HI["mute.unmute"])))).to_have_count(
        1
    )


@pytest.mark.parametrize(("width", "height"), PHONES)
def test_the_sample_voice_stands_in_the_status_strip_next_to_the_demo_chip(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    places = page.evaluate(PLACES_JS)
    assert places["sample"] == "status-pills" and places["sampleAfter"] == "demo-chip", places
    sample = page.locator("#sample-button").bounding_box()
    assert sample and sample["height"] >= TARGET_PX, sample
    assert page.locator("#tools").count() == 1 and not page.locator("#tools").is_visible(), (
        "an empty box is left between the typed box and the households"
    )


def test_the_first_two_households_are_whole_in_the_first_screen_of_a_phone(open_ui, base_url):
    page = open_idle(open_ui, base_url, 390, 844)
    rows = page.locator("#household-list li[data-id]")
    for index in (0, 1):
        box = rows.nth(index).bounding_box()
        assert box and box["y"] >= 0 and box["y"] + box["height"] <= 844, f"row {index + 1}: {box}"
    expect(page.locator("#mic-button")).to_be_in_viewport()
    typed = page.locator("#typed-input").bounding_box()
    assert typed and typed["height"] >= 72, "the typed box is smaller than it was"


def test_the_two_buttons_go_back_to_the_card_from_600px_and_come_again_below(open_ui, base_url):
    page = open_idle(open_ui, base_url, 1280, 720)
    assert (
        page.evaluate(PLACES_JS)["mute"] == "tools"
        and page.evaluate(PLACES_JS)["sample"] == "tools"
    )
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    assert page.evaluate(PLACES_JS)["mute"] == "topbar"
    page.set_viewport_size({"width": 600, "height": 900})
    page.wait_for_timeout(300)
    places = page.evaluate(PLACES_JS)
    assert places["mute"] == "tools" and places["sample"] == "tools", places
    expect(page.locator("#sample-button")).to_be_visible()


@pytest.mark.parametrize(
    ("state", "width", "height"), [(s, w.values[0], w.values[1]) for s in STATES for w in PHONES]
)
def test_the_band_under_the_title_is_at_most_40px_in_every_state_with_the_title_in_view(
    open_ui, base_url, state, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    reach(page, state)
    parts = page.evaluate(PARTS_JS)
    band = parts["next"]["top"] - parts["title"]["bottom"]
    assert band <= BAND_MAX_PX, (
        f"{state} at {width}x{height}: {band:.0f} px between the title and {parts['nextId']}"
    )


@pytest.mark.parametrize(
    ("state", "width", "height"),
    [(s, w.values[0], w.values[1]) for s in ("idle", "error", "draft") for w in PHONES],
)
def test_the_offline_notice_is_clear_of_the_block_under_it_moves_nothing_and_covers_no_word(
    open_ui, base_url, state, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    reach(page, state)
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
    where = f"{state} at {width}x{height}"
    after = page.evaluate(POSITIONS_JS)
    assert [row[0] for row in before] == [row[0] for row in after]
    moved = [
        (a[0], b[1] - a[1])
        for a, b in zip(before, after, strict=True)
        if abs(b[1] - a[1]) > MOVE_MAX_PX or abs(b[2] - a[2]) > MOVE_MAX_PX
    ]
    assert moved == [], f"{where}: the notice and the offline pill moved {moved}"
    parts = page.evaluate(PARTS_JS)
    notice = parts["notice"]
    assert notice and notice["height"] <= 88, f"{where}: {notice}"
    clear = parts["next"]["top"] - notice["bottom"]
    assert clear >= CLEAR_MIN_PX, (
        f"{where}: the notice is {clear:.0f} px from {parts['nextId']} (8 px at least)"
    )
    assert page.evaluate(COVERED_JS, {"ids": ["net-banner"], "scope": None}) == [], (
        f"{where}: it covers a word"
    )
    if parts["haloTop"] is not None:
        assert notice["bottom"] < parts["haloTop"], (
            f"{where}: the notice reaches the halo of the mic"
        )
    page.context.set_offline(False)
    expect(pill).to_be_hidden()  # online again: the pill goes
