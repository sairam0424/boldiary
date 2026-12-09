"""A failed save shows ONE message and ONE green button, and the button is Save's own size and type.

While a save has failed the pinned bar holds the notice (its circled exclamation, 3 px border, no timeout) and
the retry button ("फिर से सेव कीजिए / Save again"), which has the look of Save: green, bold, 20 px words, full
width on a phone, 72 px tall. The other save-like button ("सही है, सेव कीजिए") is not drawn then (it keeps its id
and comes back with the plain bar). On a phone the bar is at most 140 px high (it was about 170) and nothing is
covered that the plain bar did not already cover; one tap on the retry saves again, and on a 201 the saved
state follows. The keyboard goes with the button: a focus that was on Save is on the retry.

Written for lane R5 and NOT RUN there (the owner's silent mode: no browser may start); a later muted batch
runs it. No test depends on today's date: the page and the app work it out. A real save goes to a copy of the app
with an empty data folder of its own (`private_app`), so the session's store is left as it was.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.request import urlopen

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.ui_geometry import BOX_JS, COVERED_JS

pytestmark = pytest.mark.e2e

REPO = Path(__file__).resolve().parents[2]
HI = json.loads((REPO / "app/static/i18n/hi.json").read_text(encoding="utf-8"))
LAXMI = "लक्ष्मी देवी"
QUIET_REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की।"
RETRY_WORDS = "फिर से सेव कीजिए"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
MIN_SIDE_PX = 48
PHONE_BAR_MAX_PX = 140
SAME_HEIGHT_PX = (
    1  # Save and the retry are the same height wherever the bar does not have to give a little
)
PRIVATE_APP_WAIT_S = 60
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
PHONES = [pytest.param(390, 844, id="390x844"), pytest.param(320, 568, id="320x568")]

LOOK_JS = """(selector) => {
  const style = getComputedStyle(document.querySelector(selector));
  return { background: style.backgroundColor, color: style.color, border: style.borderTopColor,
           fontSize: style.fontSize, fontWeight: style.fontWeight, display: style.display };
}"""
FOCUS_ID_JS = "() => document.activeElement && document.activeElement.id"


def open_sized(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_selector("body[data-state]:not([data-state='booting'])")
    return page


def refuse_saves(page: Page) -> list[str]:
    """Answers every save with 503; nothing reaches the store. Returns the request bodies as they arrive."""
    bodies: list[str] = []

    def answer(route):
        if route.request.method == "POST":
            bodies.append(route.request.post_data or "")
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": {"code": "db_unavailable"}}),
            )
        else:
            route.continue_()

    page.route("**/api/visits", answer)
    return bodies


def fail_once_then_let_through(page: Page) -> list[int]:
    """The first save is answered with 503; the next ones reach the app. Returns the statuses of the answers."""
    seen: list[int] = []

    def answer(route):
        if route.request.method != "POST":
            route.continue_()
        elif not seen:
            seen.append(503)
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": {"code": "db_unavailable"}}),
            )
        else:
            response = route.fetch()
            seen.append(response.status)
            route.fulfill(response=response)

    page.route("**/api/visits", answer)
    return seen


@pytest.fixture
def private_app(tmp_path: Path) -> Iterator[str]:
    """A second copy of the app on a free port with an empty data folder of its own."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {
        **os.environ,
        "BOLDIARY_PORT": str(port),
        "BOLDIARY_DATA_DIR": str(tmp_path),
        "BOLDIARY_TTS_ENGINE": "off",
    }
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            deadline = time.monotonic() + PRIVATE_APP_WAIT_S
            while True:
                assert server.poll() is None, "the private copy of the app exited"
                try:
                    with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2) as answer:
                        if answer.status == 200:
                            break
                except OSError:
                    pass
                assert time.monotonic() < deadline, "the private copy never answered /healthz"
                time.sleep(0.2)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.terminate()
            server.wait(timeout=30)


def typed_draft(page: Page, report: str = QUIET_REPORT) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(report)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)


def bar_height(page: Page) -> float:
    return page.evaluate(BOX_JS, "#decision-bar")["height"]


def visible_save_buttons(page: Page) -> list[str]:
    return [
        selector
        for selector in ("#confirm-button", "#save-retry")
        if page.locator(selector).is_visible()
    ]


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_failed_save_shows_exactly_one_save_button_and_it_is_the_retry(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    refuse_saves(page)
    typed_draft(page)
    assert visible_save_buttons(page) == ["#confirm-button"], "the plain bar has Save alone"
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SETTLE_MS)
    where = f"failed save at {width}x{height}"
    assert visible_save_buttons(page) == ["#save-retry"], f"{where}: more than one save button"
    expect(page.locator("#confirm-button")).to_be_hidden()
    assert page.locator("#confirm-button").count() == 1, (
        "Save keeps its id and its place in the page"
    )
    retry = page.locator("#save-retry")
    expect(retry).to_contain_text(RETRY_WORDS)
    expect(retry).to_contain_text("Save again")
    expect(retry).not_to_contain_text(HI["confirm.button"])
    box = page.evaluate(BOX_JS, "#save-retry")
    assert box["width"] >= MIN_SIDE_PX and box["height"] >= MIN_SIDE_PX, f"{where}: {box}"
    assert 0 <= box["top"] and box["bottom"] <= box["windowHeight"], f"{where}: {box}"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_retry_is_green_and_has_the_size_of_type_of_save(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    refuse_saves(page)
    typed_draft(page)
    save_look = page.evaluate(LOOK_JS, "#confirm-button")
    save_box = page.evaluate(BOX_JS, "#confirm-button")
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    # the retry opens under the pointer that clicked Save: compare the resting looks, not :hover
    page.mouse.move(0, 0)
    page.wait_for_timeout(SETTLE_MS)
    retry_look = page.evaluate(LOOK_JS, "#save-retry")
    retry_box = page.evaluate(BOX_JS, "#save-retry")
    where = f"failed save at {width}x{height}"
    for name in ("background", "color", "border", "fontSize", "fontWeight"):
        assert retry_look[name] == save_look[name], (
            f"{where}: {name} {retry_look[name]} is not Save's"
        )
    assert save_look["background"] == "rgb(27, 94, 32)", "Save is the green of ok"
    if (
        width >= 380
    ):  # below that the bar gives a little so that a notice of two lines fits in 140 px
        assert abs(retry_box["height"] - save_box["height"]) <= SAME_HEIGHT_PX, (
            f"{where}: the retry is {retry_box['height']:.0f} px tall, Save was {save_box['height']:.0f} px"
        )
    if width <= 599:
        assert retry_box["width"] >= 0.9 * (retry_box["windowWidth"] - 2 * 16), (
            f"{where}: on a phone the retry is as wide as Save, not a small button beside something"
        )


@pytest.mark.parametrize(("width", "height"), PHONES)
def test_a_failed_bar_on_a_phone_is_at_most_140px_high(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    refuse_saves(page)
    typed_draft(page)
    plain = bar_height(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SETTLE_MS)
    failed = bar_height(page)
    assert failed <= PHONE_BAR_MAX_PX, (
        f"at {width}x{height} the failed bar is {failed:.0f} px (plain {plain:.0f})"
    )


@pytest.mark.parametrize(
    ("width", "height"),
    [pytest.param(1280, 720, id="1280x720"), pytest.param(853, 480, id="853x480")],
)
def test_a_failed_bar_on_a_laptop_is_no_taller_than_the_plain_one(open_ui, base_url, width, height):
    page = open_sized(open_ui, base_url, width, height)
    refuse_saves(page)
    typed_draft(page)
    plain = bar_height(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SETTLE_MS)
    assert bar_height(page) <= plain + 1, (
        f"at {width}x{height} the failed bar grew from {plain:.0f} px"
    )


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_failed_bar_covers_no_text_that_the_plain_bar_left_clear(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    refuse_saves(page)
    typed_draft(page)
    plain = page.evaluate(COVERED_JS, {"ids": ["decision-bar"], "scope": None})
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SETTLE_MS)
    failed = page.evaluate(COVERED_JS, {"ids": ["decision-bar"], "scope": None})
    plain_texts = [text for text, _ in plain]
    added = [text for text, _ in failed if text not in plain_texts]
    assert added == [], (
        f"at {width}x{height} the failed bar stands over text the plain bar did not: {added}"
    )


@pytest.mark.parametrize(
    ("width", "height"),
    [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")],
)
def test_the_notice_keeps_its_icon_its_3px_border_and_its_place_while_the_retry_stands(
    open_ui, base_url, width, height
):
    page = open_sized(open_ui, base_url, width, height)
    refuse_saves(page)
    typed_draft(page)
    page.locator("#confirm-button").click()
    alert = page.locator("#card-alert")
    expect(alert).to_have_text(HI["save.failed"])
    expect(alert).to_have_css("border-top-width", "3px")
    expect(alert).to_have_attribute("data-tone", "error")
    page.wait_for_timeout(7_500)  # longer than any toast: a failed save has no timeout
    expect(alert).to_be_visible()
    expect(page.locator("#save-retry")).to_be_visible()
    expect(page.locator("#toast")).to_be_hidden()


def test_the_keyboard_goes_with_the_button_a_focus_on_save_is_on_the_retry(open_ui, base_url):
    page = open_sized(open_ui, base_url, 1280, 720)
    refuse_saves(page)
    typed_draft(page)
    page.locator("#confirm-button").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    expect(page.locator("#save-retry")).to_be_focused()
    assert page.evaluate(FOCUS_ID_JS) == "save-retry"


@pytest.mark.parametrize(
    ("width", "height"),
    [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")],
)
def test_one_tap_on_the_retry_saves_again_and_the_saved_state_follows(
    open_ui, private_app, width, height
):
    page = open_sized(open_ui, private_app, width, height)
    answers = fail_once_then_let_through(page)
    typed_draft(page)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    assert answers == [503]
    page.locator("#save-retry").click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved", timeout=10_000)
    assert answers == [503, 201], "one tap on the retry made one save, and the app took it"
    expect(page.locator("#card-alert")).to_be_hidden()
    expect(page.locator("#save-retry")).to_be_hidden()
    expect(page.locator("#toast")).to_contain_text(HI["save.done"])
