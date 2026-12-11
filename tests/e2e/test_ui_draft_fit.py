"""The draft screen fits a laptop window and its rail is quiet and keeps its slots (lane R4: R4-1 and R4-4).

At 1280x720 and 1440x900, with a draft open and again after a BP fix, the red banner, all six record cards, the
pinned bar and every button of the rail (Cancel included) are wholly inside the window with the page left where
the app scrolled it. The cards keep to the height of their own content (no card is stretched to its tall
neighbour), the BP button stands in the header of the BP card from 1200 px and under its value below that, the
sample voice is put away while a draft is open and comes back after Cancel, the mute switch stays in the rail
(the read-back is spoken while the draft is open) and stops a read-back that is playing, "Send the change"
is the one loud button of the rail, the other four are quiet tiles of at least 48 px, and the slots of the
tiles do not move between the draft and the corrected draft.

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive. Nothing is
saved, so nothing is left in the shared store.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
# The BP is missing and "तेज सिर दर्द" is a red sign: the amber BP card and the red banner.
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
LAPTOPS = [pytest.param(1280, 720, id="1280x720"), pytest.param(1440, 900, id="1440x900")]
EDGE_TOLERANCE_PX = 0.5
CARD_MAX_PX = (
    130  # the height of a card of one value (about 125 px for the one with the heard words)
)
BP_CARD_MAX_PX = 200  # the BP card with its button, hint and heard words
TILE_MIN_PX = 48
SLOT_TOLERANCE_PX = 1
# the rail, and the idle tools and the waiting mic, which are parts of it too wherever they are drawn
RAIL_IDS = (
    "typed-submit",
    "readback-play",
    "stop-button",
    "correct-button",
    "cancel-draft",
    "sample-button",
    "mute-toggle",
    "mic-button",
)
TILE_IDS = ("readback-play", "stop-button", "correct-button", "cancel-draft")

# Every part of the draft screen that is drawn, with its box in the window.
BOXES_JS = """() => {
  const box = (el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: r.height, width: r.width }; };
  const shown = (el) => el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const parts = [['banner', document.getElementById('danger-banner')], ['bar', document.getElementById('decision-bar')],
    ...[...document.querySelectorAll('#record-rows > div')].map((el) => [el.id, el]),
    ...RAIL_IDS_LIST.map((id) => [id, document.getElementById(id)])];
  return { height: innerHeight, width: innerWidth, scrollY: scrollY,
           parts: Object.fromEntries(parts.filter(([, el]) => shown(el)).map(([name, el]) => [name, box(el)])) };
}""".replace("RAIL_IDS_LIST", str(list(RAIL_IDS)))
STYLE_JS = """(id) => { const s = getComputedStyle(document.getElementById(id));
  return { border: parseFloat(s.borderTopWidth), weight: s.fontWeight, size: parseFloat(s.fontSize) }; }"""


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(800)  # the page settles its scroll
    return page


def fix_the_bp(page: Page) -> None:
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    page.locator("#numfix-send").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    page.wait_for_timeout(1500)  # the flash goes, the page settles


def assert_inside(page: Page, where: str) -> dict:
    # the fullest rail there is: Listen and Stop both drawn (Stop is up while the read-back plays)
    page.evaluate(
        "() => { for (const id of ['readback-play', 'stop-button']) document.getElementById(id).hidden = false; }"
    )
    seen = page.evaluate(BOXES_JS)
    parts = seen["parts"]
    assert "banner" in parts and "bar" in parts and "cancel-draft" in parts, (where, sorted(parts))
    assert sum(name.startswith("record-") for name in parts) == 6, (where, sorted(parts))
    for name, part in parts.items():
        assert part["top"] >= -EDGE_TOLERANCE_PX, f"{where}: {name} starts above the window: {part}"
        assert part["bottom"] <= seen["height"] + EDGE_TOLERANCE_PX, (
            f"{where}: {name} is cut at the bottom of the window ({seen['height']} px): {part}"
        )
        assert (
            part["left"] >= -EDGE_TOLERANCE_PX
            and part["right"] <= seen["width"] + EDGE_TOLERANCE_PX
        ), f"{where}: {name} runs past a side of the window: {part}"
    return seen


@pytest.mark.parametrize(("width", "height"), LAPTOPS)
def test_the_banner_the_cards_the_bar_and_every_button_of_the_rail_are_inside_the_window(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    assert_inside(page, f"draft at {width}x{height}")
    fix_the_bp(page)
    assert_inside(page, f"corrected draft at {width}x{height}")


def test_the_cards_keep_to_their_own_height_and_the_bp_button_is_in_the_header_of_its_card(
    open_ui, base_url
):
    page = open_draft(open_ui, base_url, 1280, 720)
    parts = page.evaluate(BOXES_JS)["parts"]
    for name in (
        "record-visit_type",
        "record-visit_date",
        "record-symptoms",
        "record-danger_signs",
    ):
        if name in parts:
            assert parts[name]["height"] <= CARD_MAX_PX, f"{name} is stretched: {parts[name]}"
    bp = parts["record-bp"]
    assert bp["height"] <= BP_CARD_MAX_PX, f"the BP card is {bp['height']:.0f} px tall"
    button = (
        parts["bp-fix-open"]
        if "bp-fix-open" in parts
        else page.evaluate(
            "() => { const r = document.getElementById('bp-fix-open').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, height: r.height }; }"
        )
    )
    value = page.evaluate(
        "() => document.querySelector('#record-bp dd:not([class])').getBoundingClientRect().top"
    )
    assert button["bottom"] <= value + 1, "the BP button is not in the header line, above the value"
    assert button["top"] - bp["top"] < 40, "the BP button is not at the top of its card"
    assert button["height"] >= 48, "the 48 px target stays"


def test_below_1200px_the_bp_button_stays_under_the_value_where_the_card_is_too_narrow(
    open_ui, base_url
):
    page = open_draft(open_ui, base_url, 1100, 720)
    button = page.evaluate(
        "() => document.getElementById('bp-fix-open').getBoundingClientRect().top"
    )
    value = page.evaluate(
        "() => document.querySelector('#record-bp dd:not([class])').getBoundingClientRect().bottom"
    )
    assert button >= value - 1, "the button crowds the header of a 228 px card"


def test_the_sample_voice_is_put_away_during_a_draft_the_mute_switch_stays_and_both_are_back_after_cancel(
    open_ui, base_url
):
    page = open_ui(base_url).page
    page.set_viewport_size({"width": 1280, "height": 720})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(page.locator("#mute-toggle")).to_be_visible()
    expect(page.locator("#sample-button")).to_be_visible()
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#mute-toggle")).to_be_visible()
    expect(page.locator("#sample-button")).to_be_hidden()
    assert page.locator("#mute-toggle").count() == 1 and page.locator("#sample-button").count() == 1
    page.locator("#cancel-draft").click()
    expect(page.locator("#record-card")).to_be_hidden()
    expect(page.locator("#mute-toggle")).to_be_visible()
    expect(page.locator("#sample-button")).to_be_visible()


@pytest.mark.parametrize(("width", "height"), [*LAPTOPS, pytest.param(1000, 700, id="1000x700")])
def test_the_mute_switch_is_in_the_rail_inside_the_window_and_stays_there_when_pressed(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    mute = page.locator("#mute-toggle")
    expect(mute).to_be_visible()
    for pressed in ("true", "false"):
        mute.click()
        expect(mute).to_have_attribute("aria-pressed", pressed)
        seen = page.evaluate(BOXES_JS)
        box = seen["parts"]["mute-toggle"]
        assert (
            box["top"] >= -EDGE_TOLERANCE_PX and box["bottom"] <= seen["height"] + EDGE_TOLERANCE_PX
        ), f"the mute switch (pressed={pressed}) is outside the window: {box}"
        assert box["height"] >= TILE_MIN_PX, f"the mute switch is under 48 px: {box}"
        cancel = seen["parts"]["cancel-draft"]
        assert box["left"] <= cancel["left"] + EDGE_TOLERANCE_PX, "it is not under the tiles"
        assert box["right"] >= cancel["right"] - EDGE_TOLERANCE_PX, "it is not under the tiles"
        assert box["top"] >= cancel["bottom"] - EDGE_TOLERANCE_PX, "it is not under the tiles"


def test_pressing_mute_during_the_read_back_stops_the_clip(
    open_ui, base_url, require_stt, spy_audio_js
):
    """The clip is a WebAudio source: it must have started, and pressing mute must stop that very source."""
    page = open_ui(base_url, init=spy_audio_js).page
    page.set_viewport_size({"width": 1280, "height": 720})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    wait_until(page, "window.__starts >= 1", timeout_ms=DRAFT_WAIT_MS)
    assert page.evaluate("window.__stops") == 0, "the clip was already stopped before mute"
    page.locator("#mute-toggle").click()
    expect(page.locator("#mute-toggle")).to_have_attribute("aria-pressed", "true")
    wait_until(page, "window.__stops >= 1", timeout_ms=3_000)
    expect(page.locator("#status")).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=5_000
    )


def test_a_sample_draft_keeps_its_sample_replies_in_their_places_and_draws_no_mute_tile(
    open_ui, base_url, require_stt
):
    """With the sample replies up, a mute tile above them would push "Play sample yes" below the window."""
    page = open_ui(base_url).page
    page.set_viewport_size({"width": 1280, "height": 720})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(page.locator("#sample-button")).to_be_enabled(timeout=30_000)
    page.locator("#sample-button").click()
    expect(page.locator("#sample-correct-button")).to_be_visible(timeout=60_000)
    expect(page.locator("#sample-confirm-button")).to_be_visible()
    expect(page.locator("#mute-toggle")).to_be_hidden()
    window = page.evaluate("innerHeight")
    correct = page.locator("#sample-correct-button").bounding_box()
    confirm = page.locator("#sample-confirm-button").bounding_box()
    assert correct and correct["y"] + correct["height"] <= window, (
        f"{correct} in a {window} px window"
    )
    assert confirm and confirm["y"] < window, f"{confirm}: the second reply starts below the window"


def test_send_is_the_one_loud_button_and_the_four_others_are_quiet_tiles(open_ui, base_url):
    page = open_draft(open_ui, base_url, 1280, 720)
    send = page.evaluate(STYLE_JS, "typed-submit")
    assert send["border"] >= 2, f"Send the change is not the prominent button: {send}"
    parts = page.evaluate(BOXES_JS)["parts"]
    shown = [name for name in TILE_IDS if name in parts]
    assert "cancel-draft" in shown and "correct-button" in shown
    for name in shown:
        style = page.evaluate(STYLE_JS, name)
        assert style["border"] < send["border"] and style["border"] <= 1, (
            f"{name} is heavy: {style}"
        )
        assert style["weight"] in {"400", "500"}, f"{name} is bold: {style}"
        assert parts[name]["height"] >= TILE_MIN_PX, f"{name} is under 48 px: {parts[name]}"


def test_the_tiles_keep_their_slots_when_the_set_changes_with_the_state(open_ui, base_url):
    page = open_draft(open_ui, base_url, 1280, 720)
    before = page.evaluate(BOXES_JS)["parts"]
    # the same draft with Listen and Stop gone: only the two tiles that always apply are drawn, in the same places
    page.evaluate(
        "() => { for (const id of ['readback-play', 'stop-button']) document.getElementById(id).hidden = true; }"
    )
    after = page.evaluate(BOXES_JS)["parts"]
    assert "readback-play" not in after and "stop-button" not in after
    for name in ("correct-button", "cancel-draft", "typed-submit"):
        for edge in ("top", "left"):
            assert abs(before[name][edge] - after[name][edge]) <= SLOT_TOLERANCE_PX, (
                f"{name} moved ({edge}) when a tile was taken away: {before[name]} then {after[name]}"
            )
    page.evaluate(
        "() => { for (const id of ['readback-play', 'stop-button', 'correct-button']) document.getElementById(id).hidden = false; }"
    )
    fix_the_bp(page)
    fixed = page.evaluate(BOXES_JS)["parts"]
    for name in ("correct-button", "cancel-draft"):
        assert abs(before[name]["top"] - fixed[name]["top"]) <= SLOT_TOLERANCE_PX, (
            f"{name} is in another slot after the BP fix: {before[name]} then {fixed[name]}"
        )
