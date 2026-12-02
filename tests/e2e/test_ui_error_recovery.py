"""An error notice shows the way on, and nothing beside it says all clear.

The banner of a fault (the speech engine did not start, the link was lost, the microphone is blocked)
has a button, "लिखकर बताइए / Tell by typing", that moves the focus to the typed box and brings it into
view. The alert of a failed save, in the pinned bar over Save, has a button that saves again ("फिर से सेव
कीजिए / Save again"), and so has a banner that carries the same words (typing is no way on from a failed
save; the page itself writes a failed save in the bar alone). Below a laptop the BP sheet takes both away with the
Save button. Both buttons are shown and hidden by their notice and are never smaller than 48 px; a toast,
the offline line and a notice that only warns have none. While a fault notice is up the ready dot of the status strip is not green, and it
is green again once the notice is gone.

Typed flow and real failures only (the status call refused, a microphone that is not there, a save the
server refuses): nothing here needs the speech engine, so these run against the spawned app as well as
the container.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
LAXMI = "लक्ष्मी देवी"
RETRY_WORDS = "फिर से सेव कीजिए"
REPORT_WITH_BP = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
REPORT_WITHOUT_BP = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है।"
REPORT_WITHOUT_RED_FLAG = "लक्ष्मी देवी की आज एएनसी जाँच की।"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
MIN_SIDE_PX = 48
# ui.js: a danger banner with less than this above the window's top edge is as good as gone
MIN_BANNER_VISIBLE_PX = 96
SIZES = [(1280, 720), (390, 844)]
SIZE_IDS = [f"{w}x{h}" for w, h in SIZES]
# --ok, --ok-ink and --ok-bg of the style sheet: the three greens of "ready"
TOKEN_GREENS = {"rgb(27, 94, 32)", "rgb(20, 71, 26)", "rgb(230, 241, 231)"}
OK_GREEN = "rgb(27, 94, 32)"
EDGE_GREY = "rgb(107, 107, 107)"

DOT_JS = """() => {
  const pill = document.getElementById('status');
  const dot = getComputedStyle(pill, '::before');
  const text = getComputedStyle(pill);
  return {
    dot_fill: dot.backgroundColor, dot_ink: dot.color, dot_edge: dot.borderTopColor,
    dot_edge_width: dot.borderTopWidth, text: text.color, edge: text.borderTopColor, fill: text.backgroundColor,
    state: pill.dataset.state, fault: document.body.dataset.fault || null,
  };
}"""

SHOW_ERROR_JS = """async (text) => {
  const ui = await import('/static/modules/ui.js');
  ui.showError(text);
}"""


def is_green(colour: str) -> bool:
    """A token green, or any colour whose green channel stands clearly above red and blue."""
    if colour in TOKEN_GREENS:
        return True
    channels = re.findall(r"\d+(?:\.\d+)?", colour)
    if len(channels) < 3 or (len(channels) == 4 and float(channels[3]) == 0):
        return False
    red, green, blue = (float(c) for c in channels[:3])
    return green - max(red, blue) >= 15


def open_sized(open_ui, base_url: str, size: tuple[int, int], *, init: str | None = None):
    ui = open_ui(base_url, init=init)
    ui.page.set_viewport_size({"width": size[0], "height": size[1]})
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    return ui


def refuse_saves(page: Page) -> None:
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


def scripted_saves(page: Page, answers: list[str]) -> list[str]:
    """Answers the saves in order, "fail" with a server error and "ok" with a saved visit, and returns the
    request bodies as they arrive. Nothing reaches the store, so the other browser tests still find it empty."""
    bodies: list[str] = []

    def answer(route):
        if route.request.method != "POST":
            route.continue_()
            return
        bodies.append(route.request.post_data or "")
        if answers.pop(0) == "fail":
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": {"code": "db_unavailable"}}),
            )
        else:
            route.fulfill(status=201, content_type="application/json", body='{"id": 1, "red": []}')

    page.route("**/api/visits", answer)
    return bodies


def engine_unreachable(page: Page) -> None:
    """The status call is refused, so the page boots into its error state with the engine notice."""
    page.route("**/api/status", lambda route: route.abort())
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(page.locator("#error-banner")).to_have_text(HI["status.error"])


def typed_report(page: Page, text: str = REPORT_WITH_BP) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(text)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )


def box_of(page: Page, selector: str) -> dict[str, float]:
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} has no box"
    return box


def assert_target(page: Page, selector: str) -> None:
    box = box_of(page, selector)
    assert box["height"] >= MIN_SIDE_PX and box["width"] >= MIN_SIDE_PX, (selector, box)


def assert_beside_its_notice(page: Page, notice: str, button: str) -> None:
    """The button is the element right after the notice, in the notice's own region of the page."""
    follows = page.evaluate(
        "([n, b]) => document.getElementById(n).nextElementSibling === document.getElementById(b)",
        [notice, button],
    )
    assert follows, f"#{button} does not directly follow #{notice}"


# ---- the banner: engine did not start, microphone blocked ----


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_a_banner_for_an_engine_that_did_not_start_has_a_button_to_the_typed_box(
    open_ui, base_url, size
):
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    engine_unreachable(page)
    banner = page.locator("#error-banner")
    expect(banner).to_have_attribute("data-tone", "error")
    button = page.locator("#error-action")
    expect(button).to_be_visible()
    assert_target(page, "#error-action")
    assert_beside_its_notice(page, "error-banner", "error-action")
    expect(button).to_contain_text(HI["typed.label"])
    expect(button).to_contain_text(HI["typed.label_gloss"])
    expect(page.locator("#typed-input")).not_to_be_focused()
    button.click()
    expect(page.locator("#typed-input")).to_be_focused()
    expect(page.locator("#typed-input")).to_be_in_viewport()


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_a_blocked_microphone_has_the_same_button(open_ui, base_url, size):
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    mic = page.locator("#mic-button")
    expect(mic).to_be_enabled(timeout=60_000)
    mic.click()
    expect(page.locator("body")).to_have_attribute("data-state", "mic-blocked")
    expect(page.locator("#error-banner")).to_have_attribute("data-tone", "error")
    expect(page.locator("#error-banner")).to_be_visible()
    button = page.locator("#error-action")
    expect(button).to_be_visible()
    assert_target(page, "#error-action")
    # the page itself puts the focus in the typed box after a failed microphone: move it away first
    page.locator("#typed-submit").focus()
    expect(page.locator("#typed-input")).not_to_be_focused()
    button.click()
    expect(page.locator("#typed-input")).to_be_focused()
    expect(page.locator("#typed-input")).to_be_in_viewport()


def test_the_button_goes_with_the_notice_and_leaves_none_behind(open_ui, base_url):
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    expect(page.locator("#error-action")).to_be_hidden()
    engine_unreachable(page)
    expect(page.locator("#error-action")).to_be_visible()
    typed_report(page)
    expect(page.locator("#error-banner")).to_be_hidden()
    expect(page.locator("#error-action")).to_be_hidden()


# ---- the card: a failed save ----


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_a_failed_save_has_a_save_again_button_in_the_bar_and_it_works(open_ui, base_url, size):
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    bodies = scripted_saves(page, ["fail", "ok"])
    # no red flag here; with one the red banner keeps its place in the window (tests/e2e/test_ui_save_fail_banner.py)
    typed_report(page, REPORT_WITHOUT_RED_FLAG)
    expect(page.locator("#save-retry")).to_be_hidden()
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    expect(page.locator("#card-alert")).to_have_attribute("data-tone", "error")
    retry = page.locator("#save-retry")
    expect(retry).to_be_visible()
    expect(retry).to_be_in_viewport()
    assert_target(page, "#save-retry")
    assert_beside_its_notice(page, "card-alert", "save-retry")
    expect(retry).to_contain_text(RETRY_WORDS)
    expect(retry).not_to_contain_text(HI["confirm.button"])
    bar = box_of(page, "#decision-bar")
    button = box_of(page, "#save-retry")
    assert (
        bar["y"] <= button["y"] and button["y"] + button["height"] <= bar["y"] + bar["height"] + 1
    ), "the button is not in the pinned bar"
    assert len(bodies) == 1
    retry.click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved")
    expect(page.locator("#record-card")).to_be_hidden()
    expect(page.locator("#card-alert")).to_be_hidden()
    expect(retry).to_be_hidden()
    expect(page.locator("#error-banner")).to_be_hidden()
    assert len(bodies) == 2 and bodies[1] == bodies[0], "the same visit was sent again"


def test_a_save_refused_for_a_missing_field_has_no_retry_button(open_ui, base_url):
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page

    def refuse(route):
        if route.request.method == "POST":
            route.fulfill(
                status=422,
                content_type="application/json",
                body=json.dumps({"error": {"code": "missing_required", "fields": ["visit_type"]}}),
            )
        else:
            route.continue_()

    page.route("**/api/visits", refuse)
    typed_report(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_attribute("data-tone", "warn")
    expect(page.locator("#card-alert")).to_be_visible()
    expect(page.locator("#save-retry")).to_be_hidden()
    expect(page.locator("#error-action")).to_be_hidden()


# ---- no button where nothing is wrong ----


def test_a_toast_the_offline_line_and_a_warning_have_no_button(open_ui, base_url):
    no_microphone = "Object.defineProperty(navigator, 'mediaDevices', {value: undefined});"
    ui = open_sized(open_ui, base_url, SIZES[0], init=no_microphone)
    page = ui.page
    expect(page.locator("#error-banner")).to_have_text(HI["mic.insecure"])
    expect(page.locator("#error-banner")).to_have_attribute("data-tone", "warn")
    expect(page.locator("#error-action")).to_be_hidden()
    page.locator("#typed-submit").click()
    expect(page.locator("#toast")).to_have_text(HI["typed.empty"])
    expect(page.locator("#error-action")).to_be_hidden()
    page.context.set_offline(True)
    expect(page.locator("#net-banner")).to_be_visible()
    expect(page.locator("#error-action")).to_be_hidden()
    expect(page.locator("#save-retry")).to_be_hidden()
    page.context.set_offline(False)


# ---- no false all-clear ----


def test_the_ready_dot_is_not_green_beside_a_failed_save_and_is_green_again_after(
    open_ui, base_url
):
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    refuse_saves(page)
    typed_report(page)
    quiet = page.evaluate(DOT_JS)
    assert quiet["dot_fill"] == OK_GREEN, quiet
    assert quiet["fault"] in (None, "false"), quiet
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_be_visible()
    fault = page.evaluate(DOT_JS)
    assert fault["fault"] == "true", fault
    for part in ("dot_fill", "dot_ink", "dot_edge", "text", "edge", "fill"):
        assert not is_green(fault[part]), (part, fault)
    assert fault["dot_edge_width"] == "2px" and fault["dot_edge"] == EDGE_GREY, (
        "a grey outline, not a filled dot",
        fault,
    )
    page.locator("#cancel-draft").click()
    expect(page.locator("#card-alert")).to_be_hidden()
    after = page.evaluate(DOT_JS)
    assert after["fault"] == "false", after
    assert after["dot_fill"] == OK_GREEN, after
    assert after["dot_edge_width"] == "0px", after


def test_the_engine_notice_leaves_no_green_in_the_ready_pill(open_ui, base_url):
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    engine_unreachable(page)
    fault = page.evaluate(DOT_JS)
    assert fault["fault"] == "true", fault
    for part in ("dot_fill", "dot_ink", "dot_edge", "text", "edge", "fill"):
        assert not is_green(fault[part]), (part, fault)
    typed_report(page)
    expect(page.locator("#error-banner")).to_be_hidden()
    after = page.evaluate(DOT_JS)
    assert after["fault"] == "false", after
    assert after["dot_fill"] == OK_GREEN, after


def test_a_lost_link_beside_a_healthy_pill_leaves_no_green_in_it_and_the_green_returns(
    open_ui, base_url
):
    """The notice of a lost link comes up on a pill that is in a state of its own, not in the error state
    (unlike the engine notice, whose pill is already drawn in the notice colours), so only the fault rule
    of the style sheet can take the green away."""
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    typed_report(page, REPORT_WITHOUT_RED_FLAG)
    quiet = page.evaluate(DOT_JS)
    assert quiet["state"] not in ("error", "mic-blocked", "no-speech"), quiet
    assert quiet["dot_fill"] == OK_GREEN, quiet
    page.evaluate(SHOW_ERROR_JS, HI["ws.lost"])
    expect(page.locator("#error-banner")).to_be_visible()
    fault = page.evaluate(DOT_JS)
    assert fault["state"] == quiet["state"], "the pill's own state must not be what changes the dot"
    assert fault["fault"] == "true", fault
    for part in ("dot_fill", "dot_ink", "dot_edge", "text", "edge", "fill"):
        assert not is_green(fault[part]), (part, fault)
    assert fault["dot_edge_width"] == "2px" and fault["dot_edge"] == EDGE_GREY, fault
    page.evaluate(SHOW_ERROR_JS, "")
    expect(page.locator("#error-banner")).to_be_hidden()
    after = page.evaluate(DOT_JS)
    assert after["fault"] == "false", after
    assert after["dot_fill"] == OK_GREEN and after["dot_edge_width"] == "0px", after


def test_the_engine_lines_and_the_status_words_stay_as_they_were(open_ui, base_url):
    """The cue is made neutral, not rewritten: no text, id or engine line is removed by the fault."""
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    engine_lines = (
        "() => ['engine-stt', 'engine-tts', 'engine-models', 'engine-cloud'].map("
        "(id) => document.getElementById(id).textContent)"
    )
    before = page.evaluate(engine_lines)
    refuse_saves(page)
    typed_report(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_be_visible()
    for element_id in ("status", "engine-status", "engine-stt", "engine-tts", "engine-models"):
        expect(page.locator(f"#{element_id}")).to_be_attached()
    assert page.evaluate(engine_lines) == before
    expect(page.locator("#status")).to_have_text(HI["readback.title"])


# ---- what the draft screen says to do next ----


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_with_the_bp_missing_the_open_items_line_is_in_view_beside_save(open_ui, base_url, size):
    """The line that invites Save does not name the open item, so the open-items button is the prompt:
    it stands in the pinned bar with Save, both in the first screen. With the BP the one open item it names
    it: the label of the BP and the words for "not recorded"."""
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    typed_report(page, REPORT_WITHOUT_BP)
    open_items = page.locator("#open-items")
    expect(open_items).to_be_visible()
    expect(open_items).to_contain_text(f"{HI['field.bp']} {HI['field.none_said']}")
    expect(open_items).to_be_in_viewport()
    expect(page.locator("#confirm-button")).to_be_in_viewport()
    bar = box_of(page, "#decision-bar")
    for selector in ("#open-items", "#confirm-button"):
        box = box_of(page, selector)
        assert bar["y"] - 1 <= box["y"] and box["y"] + box["height"] <= bar["y"] + bar["height"] + 1


def test_save_is_outlined_while_the_bp_panel_is_open_on_a_laptop(open_ui, base_url):
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    typed_report(page, REPORT_WITHOUT_BP)
    save = page.locator("#confirm-button")
    expect(save).to_have_css("background-color", OK_GREEN)
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()
    # the fill goes through a short transition, so the page is asked until it has settled
    expect(save).to_have_css("background-color", "rgb(255, 255, 255)")
    expect(save).to_have_css("border-top-color", OK_GREEN)


# ---- the banner that repeats a failed save: the same way on as the card ----


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_a_banner_with_the_words_of_a_failed_save_saves_again_and_does_not_offer_typing(
    open_ui, base_url, size
):
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    bodies = scripted_saves(page, ["fail", "ok"])
    typed_report(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    expect(
        page.locator("#error-banner")
    ).to_be_hidden()  # the page tells a failed save once, in the bar
    expect(page.locator("#toast")).to_be_hidden()
    page.evaluate(
        SHOW_ERROR_JS, HI["save.failed"]
    )  # a notice that carries the same words, written by another caller
    expect(page.locator("#error-banner")).to_have_text(HI["save.failed"])
    button = page.locator("#error-action")
    expect(button).to_be_visible()
    assert_target(page, "#error-action")
    assert_beside_its_notice(page, "error-banner", "error-action")
    expect(button).to_have_attribute("data-next", "save")
    expect(button).to_contain_text(RETRY_WORDS)
    expect(button).not_to_contain_text(HI["typed.label"])
    expect(button).not_to_contain_text(HI["typed.label_change"])
    button.click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved")
    assert len(bodies) == 2 and bodies[1] == bodies[0], "the same visit was sent again"
    expect(page.locator("#error-banner")).to_be_hidden()
    expect(button).to_be_hidden()
    expect(page.locator("#typed-input")).not_to_be_focused()


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_with_a_draft_open_a_fault_in_the_banner_is_in_view_with_its_button(
    open_ui, base_url, size
):
    """The banner stands in the work area, below the first screen once a draft is open: the page brings it
    into view with its button, which says what the typed box says now (a draft is open: the change). The
    draft has no red flag: with one on the screen the flag stays in view instead (the next test)."""
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    typed_report(page, REPORT_WITHOUT_RED_FLAG)
    expect(page.locator("#danger-banner")).to_be_hidden()
    page.evaluate(SHOW_ERROR_JS, HI["ws.lost"])
    expect(page.locator("#error-banner")).to_have_text(HI["ws.lost"])
    expect(page.locator("#error-banner")).to_be_in_viewport()
    button = page.locator("#error-action")
    expect(button).to_be_in_viewport()
    assert_target(page, "#error-action")
    expect(button).to_have_attribute("data-next", "type")
    expect(button).to_contain_text(HI["typed.label_change"])
    expect(button).to_contain_text(HI["typed.label_change_gloss"])
    bar, mine = box_of(page, "#decision-bar"), box_of(page, "#error-action")
    apart_across = mine["x"] + mine["width"] <= bar["x"] or bar["x"] + bar["width"] <= mine["x"]
    apart_down = mine["y"] + mine["height"] <= bar["y"] + 1 or bar["y"] + bar["height"] <= mine["y"]
    assert apart_across or apart_down, "the pinned bar covers the button"
    button.click()
    expect(page.locator("#typed-input")).to_be_focused()


def danger_banner_bottom(page: Page) -> float:
    box = box_of(page, "#danger-banner")
    return box["y"] + box["height"]


@pytest.mark.parametrize("size", SIZES, ids=SIZE_IDS)
def test_with_a_red_flag_on_the_screen_a_fault_leaves_the_danger_banner_in_view(
    open_ui, base_url, size
):
    """The red danger banner is the one thing that never leaves the window because of another notice: a
    fault that comes up while a red-flag draft is open (the link is lost) does not scroll the page far
    enough to push it out, like the BP button, which keeps the same rule."""
    ui = open_sized(open_ui, base_url, size)
    page = ui.page
    typed_report(page)
    expect(page.locator("#danger-banner")).to_be_visible()
    assert danger_banner_bottom(page) >= MIN_BANNER_VISIBLE_PX, (
        "the banner is out of the window before the fault"
    )
    scroll_before = page.evaluate("() => window.scrollY")
    page.evaluate(SHOW_ERROR_JS, HI["ws.lost"])
    expect(page.locator("#error-banner")).to_have_text(HI["ws.lost"])
    expect(page.locator("#error-action")).to_be_visible()
    assert danger_banner_bottom(page) >= MIN_BANNER_VISIBLE_PX, (
        "the fault pushed the danger banner out of the window"
    )
    assert page.evaluate("() => window.scrollY") == scroll_before, "the page moved for the fault"
    page.locator("#error-action").click()
    expect(page.locator("#typed-input")).to_be_focused()


# ---- the BP sheet takes the buttons away with Save below a laptop ----

FOCUS_JS = """(id) => {
  const element = document.getElementById(id);
  element.focus();
  return document.activeElement === element;
}"""


def failed_save_with_the_sheet_open(page: Page) -> None:
    scripted_saves(page, ["fail"])
    typed_report(page, REPORT_WITHOUT_BP)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    expect(page.locator("#save-retry")).to_be_visible()
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()


def test_the_open_bp_sheet_takes_the_retry_buttons_away_with_save_below_a_laptop(open_ui, base_url):
    ui = open_sized(open_ui, base_url, SIZES[1])
    page = ui.page
    failed_save_with_the_sheet_open(page)
    for selector in ("#confirm-button", "#save-retry", "#error-action"):
        expect(page.locator(selector)).to_be_hidden()
    for element_id in ("confirm-button", "save-retry", "error-action"):
        assert not page.evaluate(FOCUS_JS, element_id), f"the keyboard can reach #{element_id}"


def test_on_a_laptop_the_retry_button_stays_beside_the_open_bp_panel(open_ui, base_url):
    ui = open_sized(open_ui, base_url, SIZES[0])
    page = ui.page
    failed_save_with_the_sheet_open(page)
    expect(page.locator("#save-retry")).to_be_visible()
    assert page.evaluate(FOCUS_JS, "save-retry")
