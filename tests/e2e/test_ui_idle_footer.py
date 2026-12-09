"""The idle page ends in one quiet footer, not four treatments (lane R4: R4-2).

The three status chips are tinted fills with a one-pixel edge (the edge keeps 3 to 1 against its fill and
against the card, the dot and the offline icon stay; the offline chip is drawn only while the browser is
offline, so that test runs online and offline), the five engine captions are one wrapped line of regular
weight, the two sentences of the note are one tinted block of regular weight at 16 px or more with no bar between
them, the saved records stand above the status band (R7-2) with 28 to 32 px between the row above them and
their heading, the note is the last block and clear of the band, and the empty-state sentence is of regular
weight. The page still fits the window (1280x720 and 1440x900) with the whole note on
screen, and the words "demo data", "prototype" and "not checked by a clinician" are still there.

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast
from tests.helpers.ui_geometry import ICON_JS

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
LAPTOPS = [pytest.param(1280, 720, id="1280x720"), pytest.param(1440, 900, id="1440x900")]
MIN_EDGE_CONTRAST = 3.0
MIN_TEXT_CONTRAST = 7.0
GAP_MIN_PX, GAP_MAX_PX = 28, 32
BAND_GAP_MIN_PX = 8  # grid row-gap between blocks: 8 px under 860 px tall, 16 px above
HEADING_TO_SENTENCE_PX = 12
ENGINE_IDS = ("engine-stt", "engine-tts", "engine-models", "engine-cloud")
OFFLINE_PILL = "#offline-ok"
CHIP_ORDER = ["demo-chip", "status", "offline-ok"]
LINE_STATES = [pytest.param(False, id="online"), pytest.param(True, id="offline")]
WORDS = ("डेमो डेटा", "प्रोटोटाइप", "चिकित्सक ने नहीं जाँची")

FOOTER_JS = """() => {
  const css = (el) => getComputedStyle(el);
  const top = (el) => el.getBoundingClientRect().top;
  const chips = [...document.querySelectorAll('#status-pills > p')].map((el) => {
    const s = css(el);
    return { id: el.id, shown: el.getClientRects().length > 0, border: parseFloat(s.borderTopWidth), edge: s.borderTopColor, fill: s.backgroundColor,
             weight: s.fontWeight, ground: css(document.getElementById('status-zone')).backgroundColor };
  });
  const captions = [document.querySelector('#engine-status h2'), ...document.querySelectorAll('#engine-status p')]
    .map((el) => ({ id: el.id || (el.querySelector('output') || {}).id || 'title', weight: css(el).fontWeight, top: top(el), shown: el.getClientRects().length > 0 }));
  const note = document.getElementById('honesty');
  const sentences = [...note.querySelectorAll('p')].map((el) => ({ size: parseFloat(css(el).fontSize), weight: css(el).fontWeight,
    ink: css(el).color, top: top(el), text: el.textContent, right: el.getBoundingClientRect().right, left: el.getBoundingClientRect().left }));
  const heading = document.querySelector('#saved-list h2');
  const empty = document.getElementById('saved-empty');
  const box = (id) => document.getElementById(id).getBoundingClientRect();
  const aboveBottom = Math.max(box('workbench').bottom, box('household-list').bottom);
  return { chips, captions, sentences, aboveBottom, savedBottom: box('saved-list').bottom,
           zone: { top: box('status-zone').top, bottom: box('status-zone').bottom },
           note: { fill: css(note).backgroundColor, top: note.getBoundingClientRect().top, bottom: note.getBoundingClientRect().bottom, bars: sentences.length },
           heading: { top: top(heading), bottom: heading.getBoundingClientRect().bottom },
           empty: { weight: css(empty).fontWeight, top: top(empty) },
           page: { scrollHeight: document.documentElement.scrollHeight, height: innerHeight, width: innerWidth } };
}"""


DOT_JS = """() => { const s = getComputedStyle(document.getElementById('status'), '::before');
  return { display: s.display, width: parseFloat(s.width), colour: s.backgroundColor }; }"""


def open_idle(open_ui, base_url: str, width: int, height: int) -> Page:
    """The idle page of an empty day: the saved visits are answered empty, whatever an earlier test saved."""
    page = open_ui(base_url).page
    page.route(
        "**/api/visits",
        lambda route: (
            route.fulfill(status=200, content_type="application/json", body="[]")
            if route.request.method == "GET"
            else route.continue_()
        ),
    )
    page.set_viewport_size({"width": width, "height": height})
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_selector("body[data-state]:not([data-state='booting'])")
    page.wait_for_timeout(500)
    return page


@pytest.mark.parametrize("offline", LINE_STATES)
@pytest.mark.parametrize(("width", "height"), LAPTOPS)
def test_the_status_chips_are_tinted_fills_with_a_one_pixel_edge_that_can_be_seen(
    open_ui, base_url, width, height, offline
):
    page = open_idle(open_ui, base_url, width, height)
    pill = page.locator(OFFLINE_PILL)
    if offline:
        page.context.set_offline(True)
        expect(pill).to_be_visible()
        page.wait_for_timeout(300)
    else:
        expect(pill).to_be_hidden()
    chips = page.evaluate(FOOTER_JS)["chips"]
    where = f"{width}x{height}, {'offline' if offline else 'online'}"
    assert [c["id"] for c in chips] == CHIP_ORDER, where
    # the pill is in the markup in both states and drawn only while the line is offline
    drawn = [c for c in chips if c["shown"]]
    assert [c["id"] for c in drawn] == (CHIP_ORDER if offline else CHIP_ORDER[:2]), where
    for chip in drawn:
        assert chip["border"] == 1, f"{chip['id']} has a {chip['border']} px outline"
        assert chip["fill"] != chip["ground"], f"{chip['id']} has no tint of its own: {chip}"
        assert contrast(chip["edge"], chip["fill"]) >= MIN_EDGE_CONTRAST, chip
        assert contrast(chip["edge"], chip["ground"]) >= MIN_EDGE_CONTRAST, chip
        assert chip["weight"] in {"400", "500"}, f"{chip['id']} is bold"
    # the dot of the status and the icon of the offline chip are still drawn (the latter while it is drawn)
    icon_chips = (("#offline-ok", "--i-wifi-off"), ("#demo-chip", "--i-info"))
    for selector, name in icon_chips if offline else icon_chips[1:]:
        icons = page.evaluate(ICON_JS, {"selector": selector, "names": [name]})
        assert icons["own"] == icons["tokens"][name], f"{selector} lost its icon"
    dot = page.evaluate(DOT_JS)
    assert dot["display"] != "none" and dot["width"] >= 8 and dot["colour"] != "rgba(0, 0, 0, 0)", (
        f"the dot of the status chip is gone: {dot}"
    )
    if offline:
        page.context.set_offline(False)


@pytest.mark.parametrize(("width", "height"), LAPTOPS)
def test_the_engine_captions_are_one_wrapped_line_of_regular_weight(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    captions = page.evaluate(FOOTER_JS)["captions"]
    ids = {c["id"] for c in captions}
    assert set(ENGINE_IDS) <= ids and "title" in ids, "an element of the engine report is gone"
    for caption in captions:
        assert caption["weight"] in {"400", "500"} and caption["weight"] != "700", caption
    drawn = [c["top"] for c in captions if c["shown"]]
    assert max(drawn) - min(drawn) < 4, f"the captions are not on one line: {captions}"


@pytest.mark.parametrize(("width", "height"), LAPTOPS)
def test_the_note_is_one_tinted_block_of_regular_sentences_with_a_clear_gap_above_the_saved_heading(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    footer = page.evaluate(FOOTER_JS)
    where = f"idle at {width}x{height}"
    assert len(footer["sentences"]) == 2
    assert footer["note"]["fill"] not in ("rgba(0, 0, 0, 0)", "transparent"), "the note has no tint"
    for sentence in footer["sentences"]:
        assert sentence["size"] >= 16 and sentence["weight"] in {"400", "500"}, (where, sentence)
        assert sentence["weight"] != "700", (where, sentence)
        assert contrast(sentence["ink"], footer["note"]["fill"]) >= MIN_TEXT_CONTRAST, (
            where,
            sentence,
        )
    # R7-2 (660f25b) stands the saved records above the status band: the page ends row above, saved list,
    # status band, note. The 28 to 32 px window is now the gap between the row above and the saved heading.
    gap = footer["heading"]["top"] - footer["aboveBottom"]
    assert GAP_MIN_PX <= gap <= GAP_MAX_PX, (
        f"{where}: {gap:.0f} px between the row above and the saved heading"
    )
    zone, note = footer["zone"], footer["note"]
    assert zone["top"] - footer["savedBottom"] >= BAND_GAP_MIN_PX - 0.5, (
        f"{where}: the saved list touches the status band"
    )
    assert note["top"] - zone["bottom"] >= BAND_GAP_MIN_PX - 0.5, (
        f"{where}: the note touches the status band"
    )
    assert note["bottom"] > footer["heading"]["bottom"], (
        f"{where}: the note is not below the saved heading"
    )
    assert footer["empty"]["weight"] in {"400", "500"} and footer["empty"]["weight"] != "700"
    page_ = footer["page"]
    assert page_["scrollHeight"] <= page_["height"], (
        f"{where}: the page is {page_['scrollHeight']} px tall"
    )
    for sentence in footer["sentences"]:
        assert 0 <= sentence["top"] < page_["height"], (
            f"{where}: a line of the note is off the window"
        )


def test_below_the_saved_heading_the_empty_sentence_is_12px_away_in_a_tall_window(
    open_ui, base_url
):
    page = open_idle(open_ui, base_url, 1440, 900)
    footer = page.evaluate(FOOTER_JS)
    assert footer["empty"]["top"] - footer["heading"]["bottom"] == pytest.approx(
        HEADING_TO_SENTENCE_PX, abs=1
    )


@pytest.mark.parametrize(("width", "height"), LAPTOPS)
def test_the_demo_prototype_and_clinician_words_stay_on_screen_at_16px_or_more(
    open_ui, base_url, width, height
):
    page = open_idle(open_ui, base_url, width, height)
    for words in WORDS:
        element = page.locator("#status-zone, #honesty").get_by_text(words).first
        expect(element).to_be_in_viewport()
        assert (
            page.evaluate(
                "(el) => parseFloat(getComputedStyle(el).fontSize)", element.element_handle()
            )
            >= 16
        )
