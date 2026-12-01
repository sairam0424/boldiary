"""Every fault and success state the page can be in tells it once, in a place that covers nothing.

A failed save, a saved visit, a lost link, an engine that did not start and a blocked microphone are each
reached through the page's own path (a save answered with 503, a save answered with 201, a socket closed in
the middle of a turn, a status call that fails, a microphone that is not allowed) at 1280x720 and 390x844.
In each one: one notice is on the screen, no sentence is printed twice within 150 px, no text is under the
notice, and a red danger banner that was in the window still is.

The failed save stands in the pinned bar over Save, with an icon of its own (a circled exclamation), its
words, one button of at least 48 px that tries again, and no timeout. The saved visit is a check in a circle,
in the flow under the households, gone in about six seconds, and the visit itself is shown: the household's
"done" chip is in the window and outlined. A lost link, an engine that did not start and a blocked microphone
leave the microphone's caption empty rather than repeat the notice, and the button that says "type" is not
printed over the box's own label of the same words.

Nothing here saves anything: the saves are answered by the test, so the other browser tests find the store as
they left it. No test depends on today's date: the date is read from the page. The file name starts with
test_ui_ so that it sorts after the tests that use `open_app`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.ui_geometry import (
    BANNER_BOX_JS,
    BOX_JS,
    COVERED_JS,
    DUPLICATE_RANGE_PX,
    DUPLICATES_JS,
    ICON_JS,
    MIN_SENTENCE_CHARS,
    VISIBLE_NOTICES_JS,
)

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
LAXMI = "लक्ष्मी देवी"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
MIN_SIDE_PX = 48
BANNER_LEAST_PX = (
    96  # the rule of ui.js: a banner with less than this in the window is as good as gone
)
SAVED_GONE_AFTER_MS = 7_500
SAVED_STILL_UP_MS = 4_500
RETRY_WORDS = "फिर से सेव कीजिए"
# The same sentences as tests/e2e/test_ui_save_fail_banner.py: a red sign (headache), a plain BP, a quiet one.
RED_REPORT = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
QUIET_REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की।"
SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]
ALL_SIZES = [
    *SIZES,
    pytest.param(853, 480, id="853x480"),
    pytest.param(320, 568, id="320x568"),
]

# A microphone that is there (a silent stream) and a speech socket that is opened and then closed in the
# middle of the first turn: the page's own "the link was lost" path.
SILENT_MICROPHONE_JS = """
(() => {
  const stream = () => {
    const context = new AudioContext();
    const destination = context.createMediaStreamDestination();
    const oscillator = context.createOscillator();
    oscillator.connect(destination);
    oscillator.start();
    return Promise.resolve(destination.stream);
  };
  Object.defineProperty(navigator.mediaDevices, 'getUserMedia', { value: stream, configurable: true });
})();
"""

TODAY_JS = "() => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())"
HOUSEHOLD_ID_JS = """(name) => [...document.querySelectorAll('#household-list li')]
  .find((li) => li.textContent.includes(name)).dataset.id"""
DONE_CHIP_JS = """(id) => {
  const chip = [...document.querySelectorAll('#household-list li')]
    .find((li) => li.dataset.id === id).querySelector('.chip[data-kind="done"]');
  if (!chip) return null;
  const box = chip.getBoundingClientRect();
  return { top: box.top, bottom: box.bottom, left: box.left, right: box.right, height: innerHeight,
           width: innerWidth, flashed: chip.classList.contains('flash') };
}"""


def open_sized(open_ui, base_url: str, width: int, height: int, *, init: str | None = None) -> Page:
    page = open_ui(base_url, init=init).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_selector("body[data-state]:not([data-state='booting'])")
    return page


def answer_saves(page: Page, status: int, listed: list[dict] | None = None) -> list[str]:
    """Answers every save with `status` (503 refuses, 201 saves) and, once a save went through, lists `listed`
    as the visits. Nothing reaches the store. Returns the request bodies as they arrive."""
    bodies: list[str] = []

    def answer(route):
        if route.request.method == "POST":
            bodies.append(route.request.post_data or "")
            if status == 201:
                route.fulfill(
                    status=201, content_type="application/json", body='{"id": 1, "red": []}'
                )
            else:
                route.fulfill(
                    status=status,
                    content_type="application/json",
                    body=json.dumps({"error": {"code": "db_unavailable"}}),
                )
        elif status == 201 and listed is not None and bodies:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(listed))
        else:
            route.continue_()

    page.route("**/api/visits", answer)
    return bodies


def typed_draft(page: Page, report: str) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(report)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)


def assert_one_clear_notice(
    page: Page, expected: str, parts: tuple[str, ...], where: str, *, scope: str | None = None
) -> None:
    """One notice on the screen (`expected`), no sentence twice within 150 px, no text under `parts` (with a
    red banner that keeps its place, the page cannot be moved to bring the lower rows above the bar, so only
    the text inside `scope`, the BP row she has to act on, is held to it)."""
    assert page.evaluate(VISIBLE_NOTICES_JS) == [expected], f"{where}: not exactly one notice"
    twice = page.evaluate(
        DUPLICATES_JS, {"minChars": MIN_SENTENCE_CHARS, "range": DUPLICATE_RANGE_PX}
    )
    assert twice == [], f"{where}: printed twice within {DUPLICATE_RANGE_PX} px: {twice}"
    covered = page.evaluate(COVERED_JS, {"ids": list(parts), "scope": scope})
    assert covered == [], f"{where}: text under the notice: {covered}"


def assert_banner_kept(page: Page, before: dict | None, where: str) -> None:
    if before is None:
        return
    after = page.evaluate(BANNER_BOX_JS)
    assert after is not None, f"{where}: the danger banner is gone"
    assert after["bottom"] > BANNER_LEAST_PX and after["top"] < after["height"], (
        f"{where}: the danger banner left the window: {before} -> {after}"
    )


# ---- a failed save ----


@pytest.mark.parametrize(("width", "height"), SIZES)
@pytest.mark.parametrize("report", [RED_REPORT, QUIET_REPORT], ids=["red-flag", "quiet"])
def test_a_failed_save_is_one_notice_in_the_bar_with_a_way_to_try_again(
    open_ui, base_url, width, height, report
):
    page = open_sized(open_ui, base_url, width, height)
    bodies = answer_saves(page, 503)
    typed_draft(page, report)
    before = page.evaluate(BANNER_BOX_JS)
    page.locator("#confirm-button").click()
    alert = page.locator("#card-alert")
    expect(alert).to_have_text(HI["save.failed"])
    expect(alert).to_have_attribute("data-tone", "error")
    expect(alert).to_have_attribute("role", "alert")
    page.wait_for_timeout(SETTLE_MS)
    where = f"failed save at {width}x{height} ({'red flag' if before else 'quiet'})"
    assert_one_clear_notice(
        page,
        "card-alert",
        ("card-alert", "save-retry"),
        where,
        scope="#record-bp" if before else None,
    )
    assert_banner_kept(page, before, where)
    # the notice is part of the pinned bar, over Save, and in the window
    assert page.evaluate(
        "() => document.getElementById('decision-bar').contains(document.getElementById('card-alert'))"
    )
    notice, retry_box = page.evaluate(BOX_JS, "#card-alert"), page.evaluate(BOX_JS, "#save-retry")
    save = page.evaluate(BOX_JS, "#confirm-button")
    group = {  # the notice and its button, as one block
        "left": min(notice["left"], retry_box["left"]),
        "right": max(notice["right"], retry_box["right"]),
        "top": min(notice["top"], retry_box["top"]),
        "bottom": max(notice["bottom"], retry_box["bottom"]),
    }
    near = max(
        group["left"] - save["right"],
        save["left"] - group["right"],
        group["top"] - save["bottom"],
        save["top"] - group["bottom"],
    )
    assert near <= 24, (
        f"{where}: the notice and its button are {near:.0f} px from Save, not attached to it"
    )
    assert 0 <= notice["top"] and notice["bottom"] <= notice["windowHeight"], (
        f"{where}: the notice is out of the window"
    )
    # one button of at least 48 px tries again, with words of its own
    retry = page.locator("#save-retry")
    expect(retry).to_be_visible()
    expect(retry).to_contain_text(RETRY_WORDS)
    box = page.evaluate(BOX_JS, "#save-retry")
    assert box["width"] >= MIN_SIDE_PX and box["height"] >= MIN_SIDE_PX, box
    assert len(bodies) == 1
    retry.click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"], timeout=5_000)
    assert len(bodies) == 2 and bodies[1] == bodies[0], "the same visit was sent again"


@pytest.mark.parametrize(("width", "height"), ALL_SIZES)
def test_a_failed_save_covers_no_record_text_at_any_size(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    answer_saves(page, 503)
    typed_draft(page, QUIET_REPORT)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SETTLE_MS)
    assert_one_clear_notice(
        page, "card-alert", ("card-alert", "save-retry"), f"failed save at {width}x{height}"
    )


def test_a_failed_save_has_an_icon_of_its_own_a_heavy_border_and_the_notice_colours(
    open_ui, base_url
):
    page = open_sized(open_ui, base_url, 390, 844)
    answer_saves(page, 503)
    typed_draft(page, QUIET_REPORT)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    icons = page.evaluate(
        ICON_JS,
        {
            "selector": "#card-alert",
            "names": ["--i-alert-circle", "--i-info", "--i-triangle", "--i-check-circle"],
        },
    )
    tokens = icons["tokens"]
    assert icons["own"] == tokens["--i-alert-circle"], "the failed save has no circled exclamation"
    for other in ("--i-info", "--i-triangle", "--i-check-circle"):
        assert icons["own"] != tokens[other], f"the failed save wears the icon {other}"
    expect(page.locator("#card-alert")).to_have_css("border-top-width", "3px")
    colours = page.evaluate(
        """() => {
          const probe = document.createElement('i');
          document.body.append(probe);
          const token = (name) => { probe.style.color = 'var(' + name + ')'; return getComputedStyle(probe).color; };
          const out = { fg: token('--notice-fg'), bg: token('--notice-bg'), edge: token('--notice-edge') };
          probe.remove();
          const style = getComputedStyle(document.getElementById('card-alert'));
          return { ...out, color: style.color, background: style.backgroundColor, border: style.borderTopColor };
        }"""
    )
    assert colours["color"] == colours["fg"] and colours["background"] == colours["bg"]
    assert colours["border"] == colours["edge"], "never red, never amber"


def test_a_failed_save_stays_until_it_is_dealt_with(open_ui, base_url):
    page = open_sized(open_ui, base_url, 1280, 720)
    answer_saves(page, 503)
    typed_draft(page, QUIET_REPORT)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SAVED_GONE_AFTER_MS)  # longer than any toast of the page
    expect(page.locator("#card-alert")).to_be_visible()
    expect(page.locator("#save-retry")).to_be_visible()
    page.locator("#cancel-draft").click()
    expect(page.locator("#card-alert")).to_be_hidden()


# ---- a saved visit ----


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_saved_visit_is_a_check_in_the_flow_and_the_visit_is_shown(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    household = page.evaluate(HOUSEHOLD_ID_JS, LAXMI)
    today = page.evaluate(TODAY_JS)
    saved_visit = {
        "id": "saved-by-the-test",
        "beneficiary_id": household,
        "beneficiary_name": LAXMI,
        "visit_date": today,
        "created_at": today + "T11:42:00+05:30",
        "corrections": 0,
        "confirmed_via": "button",
        "record": {"bp": None},
        "danger": [],
    }
    bodies = answer_saves(page, 201, [saved_visit])
    typed_draft(page, QUIET_REPORT)
    page.locator("#confirm-button").click()
    toast = page.locator("#toast")
    expect(toast).to_be_visible()
    expect(toast).to_contain_text(HI["save.done"])
    expect(toast).to_contain_text(LAXMI)
    assert len(bodies) == 1
    where = f"saved at {width}x{height}"
    expect(
        page.locator("#household-list li", has_text=LAXMI).locator('.chip[data-kind="done"]')
    ).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    assert_one_clear_notice(page, "toast", ("toast",), where)
    # a check in a circle, not the "i" of an information notice
    icons = page.evaluate(
        ICON_JS, {"selector": "#toast", "names": ["--i-check-circle", "--i-info"]}
    )
    assert icons["own"] == icons["tokens"]["--i-check-circle"], (
        "the confirmation is not a check in a circle"
    )
    assert icons["own"] != icons["tokens"]["--i-info"]
    # the toast covers no heading: it is in the flow, under the households
    assert page.evaluate(
        "() => document.getElementById('household-list').contains(document.getElementById('toast'))"
    )
    box = page.evaluate(BOX_JS, "#toast")
    assert 0 <= box["top"] and box["bottom"] <= box["windowHeight"], (
        f"{where}: the toast is out of the window: {box}"
    )
    # the saved visit itself is in the window, and it was outlined
    chip = page.evaluate(DONE_CHIP_JS, household)
    assert chip is not None, f"{where}: the household has no done chip"
    assert 0 <= chip["top"] and chip["bottom"] <= chip["height"], (
        f"{where}: the done chip is out of the window: {chip}"
    )
    assert chip["flashed"], f"{where}: the done chip was not outlined"
    expect(page.locator("#household-list .chip.flash")).to_have_count(1)
    # about six seconds: still there at four, gone by seven and a half
    page.wait_for_timeout(SAVED_STILL_UP_MS - SETTLE_MS)
    expect(toast).to_be_visible()
    page.wait_for_timeout(SAVED_GONE_AFTER_MS - SAVED_STILL_UP_MS)
    expect(toast).to_be_hidden()
    expect(page.locator("#household-list .chip.flash")).to_have_count(0)


# ---- a lost link, an engine that did not start, a blocked microphone ----


def assert_the_microphone_caption_does_not_repeat_the_notice(page: Page, where: str) -> None:
    notice = page.locator("#error-banner").inner_text().strip()
    caption = page.locator("#mic-caption").inner_text().strip()
    assert caption != notice, f"{where}: the caption under the microphone repeats the notice"
    label = page.locator("#typed label")
    expect(label).to_be_hidden()  # the button above the box says the same words
    expect(page.locator("#error-action")).to_be_visible()
    assert page.locator("#typed-input").get_attribute("aria-label"), (
        f"{where}: the box lost its name"
    )


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_lost_link_is_one_notice_and_the_microphone_stays_pressable(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height, init=SILENT_MICROPHONE_JS)

    def handler(socket):
        def on_message(message):
            if isinstance(message, str) and '"hello"' in message:
                socket.send(json.dumps({"t": "ready", "model": "test", "max_turn_s": 30}))
            elif isinstance(message, str) and '"turn"' in message:
                socket.close(code=1011, reason="the link was lost")

        socket.on_message(on_message)

    page.route_web_socket("**/ws/stt", handler)
    page.locator("#mic-button").click()
    expect(page.locator("body")).to_have_attribute("data-state", "error")
    expect(page.locator("#error-banner")).to_have_text(HI["ws.lost"])
    page.wait_for_timeout(SETTLE_MS)
    where = f"link lost at {width}x{height}"
    assert_one_clear_notice(page, "error-banner", ("error-banner", "error-action"), where)
    assert_the_microphone_caption_does_not_repeat_the_notice(page, where)
    expect(page.locator("#mic-button")).to_be_enabled()  # the notice says "press it again"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_an_engine_that_did_not_start_is_one_notice(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    page.route("**/api/status", lambda route: route.abort())
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(page.locator("#error-banner")).to_have_text(HI["status.error"])
    page.wait_for_timeout(SETTLE_MS)
    where = f"engine error at {width}x{height}"
    assert_one_clear_notice(page, "error-banner", ("error-banner", "error-action"), where)
    assert_the_microphone_caption_does_not_repeat_the_notice(page, where)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_blocked_microphone_is_one_notice(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    mic = page.locator("#mic-button")
    expect(mic).to_be_enabled(timeout=60_000)
    mic.click()
    expect(page.locator("body")).to_have_attribute("data-state", "mic-blocked")
    expect(page.locator("#error-banner")).to_have_attribute("data-tone", "error")
    page.wait_for_timeout(SETTLE_MS)
    where = f"mic blocked at {width}x{height}"
    assert_one_clear_notice(page, "error-banner", ("error-banner", "error-action"), where)
    assert_the_microphone_caption_does_not_repeat_the_notice(page, where)
