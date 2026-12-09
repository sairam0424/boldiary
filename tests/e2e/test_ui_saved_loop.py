"""A save closes the loop on the screen.

After a REAL save (into a copy of the app with an empty data folder, not a forced or faked one) at 1280x720 and
390x844: the household that was saved goes from its neutral due chip (since R7-6 only an overdue chip is amber)
to the green "done" chip with its check (only
that household, not the first and not another; the words are the existing "आज की विज़िट हो गई", which never says
that the ANM or the PHC was told), the first lines of the saved visit's own card in the list of saved records are
inside the window together with that chip and are outlined once, and the confirmation is a check in a circle, the
name of the person and about 20 px, in the flow under the households (it covers no heading) for about six seconds.
The ring is drawn without its fade for a reader who asked for less motion.

Written for lane R5 and NOT RUN there (the owner's silent mode: no browser may start); a later muted batch runs
it. No test depends on today's date: the page and the app work it out.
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

from tests.helpers.ui_geometry import BOX_JS

pytestmark = pytest.mark.e2e

REPO = Path(__file__).resolve().parents[2]
HI = json.loads((REPO / "app/static/i18n/hi.json").read_text(encoding="utf-8"))
LAXMI = "लक्ष्मी देवी"
FIRST_HOUSEHOLD_MARK = "कमला देवी"
QUIET_REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की।"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
FIRST_LINES_PX = 96  # saved-flash.js: how much of the card counts as its first lines
PRIVATE_APP_WAIT_S = 60
SAVED_STILL_UP_MS = 4_500
SAVED_GONE_AFTER_MS = 7_500
SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]

DONE_CHIP_JS = """(name) => {
  const house = [...document.querySelectorAll('#household-list li')].find((li) => li.textContent.includes(name));
  const chips = [...house.querySelectorAll('.chip')].map((chip) => chip.dataset.kind);
  const chip = house.querySelector('.chip[data-kind="done"]');
  if (!chip) return { kinds: chips, box: null };
  const box = chip.getBoundingClientRect();
  const style = getComputedStyle(chip);
  return { kinds: chips, text: chip.textContent.trim(), flashed: chip.classList.contains('flash'),
           border: style.borderTopColor, color: style.color,
           box: { top: box.top, bottom: box.bottom, left: box.left, right: box.right },
           windowHeight: innerHeight, windowWidth: innerWidth };
}"""
KINDS_JS = """(name) => {
  const house = [...document.querySelectorAll('#household-list li')].find((li) => li.textContent.includes(name));
  return [...house.querySelectorAll('.chip')].map((chip) => chip.dataset.kind);
}"""
CARD_JS = """(args) => {
  const cards = [...document.querySelectorAll('#saved-list [data-testid="saved-item"]')];
  const card = cards.find((item) => item.textContent.includes(args.name));
  if (!card) return null;
  const box = card.getBoundingClientRect();
  const style = getComputedStyle(card);
  return { top: box.top, bottom: box.bottom, left: box.left, right: box.right, count: cards.length,
           windowHeight: innerHeight, flashed: card.classList.contains('flash'),
           outlineWidth: style.outlineWidth, outlineStyle: style.outlineStyle,
           animationName: style.animationName, visitId: card.dataset.id };
}"""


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


def open_sized(open_ui, base_url: str, width: int, height: int, **kwargs) -> Page:
    ui = open_ui(base_url, **kwargs)
    page = ui.page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_selector("body[data-state]:not([data-state='booting'])")
    return page


def typed_draft(page: Page, report: str = QUIET_REPORT) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(report)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)


def real_save(page: Page) -> list[int]:
    """Presses Save for real and returns the statuses the app answered the save with."""
    statuses: list[int] = []
    page.on(
        "response",
        lambda response: (
            statuses.append(response.status)
            if response.request.method == "POST" and response.url.endswith("/api/visits")
            else None
        ),
    )
    page.locator("#confirm-button").click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved", timeout=10_000)
    expect(
        page.locator("#household-list li", has_text=LAXMI).locator('.chip[data-kind="done"]')
    ).to_be_visible()
    return statuses


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_household_that_was_saved_has_the_done_chip_and_no_other_does(
    open_ui, private_app, width, height
):
    page = open_sized(open_ui, private_app, width, height)
    before = page.evaluate(KINDS_JS, LAXMI)
    assert "done" not in before and "due" in before, f"before the save: {before}"
    first_before = page.evaluate(KINDS_JS, FIRST_HOUSEHOLD_MARK)
    typed_draft(page)
    assert real_save(page) == [201]
    after = page.evaluate(DONE_CHIP_JS, LAXMI)
    where = f"saved at {width}x{height}"
    assert after["kinds"] == ["done"], (
        f"{where}: the household reads {after['kinds']}, not just done"
    )
    assert after["text"] == HI["household.done"]
    assert "ANM" not in after["text"] and "PHC" not in after["text"]
    assert after["border"] == "rgb(27, 94, 32)", "the done chip is the green of ok"
    assert page.evaluate(KINDS_JS, FIRST_HOUSEHOLD_MARK) == first_before, (
        f"{where}: the first household changed, but it was not the one that was saved"
    )
    done_count = page.locator('#household-list .chip[data-kind="done"]').count()
    assert done_count == 1, f"{where}: {done_count} households read as done"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_done_chip_and_the_first_lines_of_the_saved_card_are_both_in_the_window(
    open_ui, private_app, width, height
):
    page = open_sized(open_ui, private_app, width, height)
    typed_draft(page)
    real_save(page)
    page.wait_for_timeout(SETTLE_MS)
    where = f"saved at {width}x{height}"
    chip = page.evaluate(DONE_CHIP_JS, LAXMI)
    card = page.evaluate(CARD_JS, {"name": LAXMI})
    assert chip["box"] is not None, f"{where}: no done chip"
    assert card is not None, f"{where}: the saved list has no card for {LAXMI}"
    assert 0 <= chip["box"]["top"] and chip["box"]["bottom"] <= chip["windowHeight"], (
        f"{where}: the done chip is out of the window: {chip['box']}"
    )
    first_lines = min(card["bottom"], card["top"] + FIRST_LINES_PX)
    assert 0 <= card["top"] and first_lines <= card["windowHeight"], (
        f"{where}: the first lines of the saved card are out of the window: {card}"
    )


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_chip_and_the_card_of_the_saved_visit_are_outlined_once_and_the_ring_goes(
    open_ui, private_app, width, height
):
    page = open_sized(open_ui, private_app, width, height)
    typed_draft(page)
    real_save(page)
    where = f"saved at {width}x{height}"
    expect(page.locator("#saved-list [data-testid='saved-item'].flash")).to_have_count(1)
    expect(page.locator("#household-list .chip.flash")).to_have_count(1)
    card = page.evaluate(CARD_JS, {"name": LAXMI})
    assert card["flashed"], f"{where}: the saved card was not outlined"
    assert card["outlineStyle"] == "solid" and card["outlineWidth"] == "3px", card
    page.wait_for_timeout(2_500)  # the ring is on for 1.6 seconds
    expect(page.locator("#saved-list .flash")).to_have_count(0)
    expect(page.locator("#household-list .chip.flash")).to_have_count(0)


def test_the_ring_is_drawn_still_for_a_reader_who_asked_for_less_motion(open_ui, private_app):
    page = open_sized(open_ui, private_app, 1280, 720)
    page.emulate_media(reduced_motion="reduce")
    typed_draft(page)
    real_save(page)
    card = page.evaluate(CARD_JS, {"name": LAXMI})
    assert card["flashed"]
    assert card["animationName"] == "none", "no fade under reduced motion"
    assert card["outlineStyle"] == "solid" and card["outlineWidth"] == "3px"


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_confirmation_is_a_20px_check_with_the_name_in_the_flow_for_about_six_seconds(
    open_ui, private_app, width, height
):
    page = open_sized(open_ui, private_app, width, height)
    typed_draft(page)
    real_save(page)
    toast = page.locator("#toast")
    expect(toast).to_be_visible()
    expect(toast).to_contain_text(HI["save.done"])
    expect(toast).to_contain_text(LAXMI)
    expect(toast).to_have_attribute("data-tone", "ok")
    expect(toast).to_have_css("font-size", "20px")
    expect(toast).to_have_css("position", "static")
    assert page.evaluate(
        "() => document.getElementById('household-list').contains(document.getElementById('toast'))"
    ), "the confirmation stands in the flow under the households, over no heading"
    box = page.evaluate(BOX_JS, "#toast")
    assert 0 <= box["top"] and box["bottom"] <= box["windowHeight"], (
        f"the toast is out of the window: {box}"
    )
    page.wait_for_timeout(SAVED_STILL_UP_MS - SETTLE_MS)
    expect(toast).to_be_visible()
    page.wait_for_timeout(SAVED_GONE_AFTER_MS - SAVED_STILL_UP_MS)
    expect(toast).to_be_hidden()
