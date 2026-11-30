"""The idle first screen is compact: the engine report is one line, the title is a row, the helper controls
sit side by side and the households stand beside the mic.

These are CSS facts, read from the style sheet as data (the browser guard is tests/e2e/test_ui_layout_guard.py).
What must not change is pinned too: every line of the engine report stays on the page with its ids and its
one English gloss, and the households move beside the mic only while no draft is open, because after a draft
the typed box comes before the households (tests/e2e/test_ui_decision_bar.py).
"""

from __future__ import annotations

from tests.helpers.page_markup import declared, parse_page, style_rules

WIDE = "@media (min-width: 900px)"
TABLET = "@media (min-width: 600px)"
IDLE = "main:has(#record-card[hidden])"
ENGINE_LINES = ("engine-stt", "engine-tts", "engine-models", "engine-cloud")


def test_the_engine_report_is_one_wrapping_line() -> None:
    rule = declared("#engine-status")
    assert rule.get("display") == "flex"
    assert rule.get("flex-wrap") == "wrap"
    assert declared("#engine-status h2").get("margin") == "0"
    assert declared("#engine-status p").get("margin") == "0"
    assert declared("#engine-status .gloss").get("display") == "inline"


def test_the_engine_report_is_never_hidden_or_collapsed() -> None:
    for _, selectors, body in style_rules():
        if any(s.startswith("#engine-status") for s in selectors):
            assert body.get("display") != "none", selectors
            assert body.get("visibility") != "hidden", selectors
    page = parse_page()
    section = page.by_id("engine-status")
    assert "details" not in {a.tag for a in section.ancestors()}
    assert section.attrs.get("data-ready") == "loading"
    inside = {e.attrs.get("id") for e in section.walk()}
    assert set(ENGINE_LINES) <= inside
    glosses = [e for e in section.walk() if "gloss" in (e.attrs.get("class") or "")]
    assert len(glosses) == 1


def test_the_title_is_a_row() -> None:
    rule = declared("h1")
    assert rule.get("display") == "flex"
    assert rule.get("flex-wrap") == "wrap"


def test_on_a_wide_screen_the_engine_report_takes_a_row_of_the_grid() -> None:
    assert declared("main > #engine-status", WIDE).get("grid-column") == "1 / -1"


def test_while_no_draft_is_open_the_households_fill_the_cell_beside_the_mic() -> None:
    assert declared(IDLE, WIDE).get("grid-auto-flow") == "row dense"
    assert declared(f"{IDLE} > #capture", WIDE).get("grid-column") == "1"
    assert declared(f"{IDLE} > #household-list", WIDE).get("grid-column") == "2"
    assert declared(f"{IDLE} > #saved-list", WIDE).get("grid-column") == "1 / -1"


def test_the_dense_placement_is_not_unconditional() -> None:
    assert "grid-auto-flow" not in declared("main", WIDE), (
        "with a draft open the households must stay after the typed box"
    )
    assert "grid-auto-flow" not in declared("main")


def test_below_a_tablet_the_helper_controls_stay_stacked() -> None:
    assert "grid-template-columns" not in declared("#capture")


def test_from_a_tablet_up_the_helper_controls_and_the_timer_share_rows() -> None:
    assert declared("#capture", TABLET).get("grid-template-columns") == "1fr 1fr"
    assert declared("#capture > #mic-button", TABLET).get("grid-column") == "1 / -1"
    assert declared("#capture > #sample-pill", TABLET).get("grid-column") == "1 / -1"


def test_the_buttons_keep_the_48px_target() -> None:
    assert declared("button").get("min-height") == "var(--target)"
    for _, selectors, body in style_rules():
        if any(s.startswith("#capture") or s.startswith("#mute-toggle") for s in selectors):
            assert "min-height" not in body, selectors
