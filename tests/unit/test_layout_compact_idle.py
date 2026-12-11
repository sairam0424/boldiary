"""The idle first screen is compact: the engine report is one line in the status strip, the title is a mark
beside the name, the timer shares a row with the waveform, the helper buttons pair up on a laptop and the
households stand beside the workbench (the mic and the typed box).

These are CSS facts, read from the style sheet as data (the browser guard is tests/e2e/test_ui_layout_guard.py).
What must not change is pinned too: every line of the engine report stays on the page with its ids and its
one English gloss, and the households stand beside the workbench only while no draft is open, because with a
draft open the card takes the full row and the households go below it (tests/e2e/test_ui_decision_bar.py).
"""

from __future__ import annotations

from tests.helpers.page_markup import declared, parse_page, style_rules

WIDE = "@media (min-width: 900px)"
SPLIT = "@media (min-width: 800px)"
LAPTOP = "@media (min-width: 1000px)"
LISTENING_OR_THINKING = 'body:is([data-state="listening"], [data-state="thinking"]) #live'
ENGINE_LINES = ("engine-stt", "engine-tts", "engine-models", "engine-cloud")


def _joined(selector: str, media: str | None = None) -> dict[str, str]:
    """Like `declared`, for a selector with a comma inside `:is(...)`, which the parser splits in two."""
    merged: dict[str, str] = {}
    for block_media, group, body in style_rules():
        if block_media == media and ", ".join(group) == selector:
            merged.update(body)
    return merged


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
    assert rule.get("display") == "grid"
    assert rule.get("grid-template-columns") == "auto minmax(0, 1fr)", "the mark, then the title"
    assert declared("h1 > *").get("grid-column") == "2", "the name and its gloss beside the mark"
    assert declared("#topbar h1::before").get("grid-row") == "1 / span 2", "the mark spans both"


def test_on_a_wide_screen_the_engine_report_takes_a_row_of_the_grid() -> None:
    assert declared("main > #status-zone", SPLIT).get("grid-column") == "1 / -1"
    page = parse_page()
    zone = page.by_id("status-zone")
    assert zone.parent is not None and zone.parent.tag == "main"
    assert zone in page.by_id("engine-status").ancestors(), "the report is in the strip"


def test_while_no_draft_is_open_the_households_fill_the_cell_beside_the_mic() -> None:
    columns = declared("main", SPLIT).get("grid-template-columns", "")
    assert columns.count("minmax(") == 2, "two columns from 800 px"
    assert declared("main > #workbench", SPLIT).get("grid-column") == "1"
    assert declared("main > #household-list", SPLIT).get("grid-column") == "2"
    assert declared("main > #saved-list", SPLIT).get("grid-column") == "1 / -1"
    assert "grid-auto-flow" not in declared("main", SPLIT)
    open_draft = declared("#record-card:not([hidden]) ~ #household-list", SPLIT)
    assert open_draft.get("grid-column") == "1 / -1", "with a draft open the households go below"
    assert declared("main").get("grid-template-columns") == "minmax(0, 1fr)", "one column below 800"


def test_the_dense_placement_is_not_unconditional() -> None:
    assert "grid-auto-flow" not in declared("main", WIDE), (
        "with a draft open the households must stay after the typed box"
    )
    assert "grid-auto-flow" not in declared("main")


def test_below_a_tablet_the_helper_controls_stay_stacked() -> None:
    assert "grid-template-columns" not in declared("#capture")


def test_the_timer_and_waveform_share_a_row_and_the_helper_buttons_pair_up_from_1000px() -> None:
    live = declared("#live")
    assert live.get("display") == "none", "the timer row is for listening and thinking only"
    assert live.get("grid-template-columns") == "auto minmax(0, 22rem)", "timer, then waveform"
    assert _joined(LISTENING_OR_THINKING).get("display") == "grid"
    live_ids = {e.attrs.get("id") for e in parse_page().by_id("live").walk()}
    assert {"timer", "waveform"} <= live_ids
    assert declared("#tools").get("grid-template-columns") == "minmax(0, 1fr)", "stacked below 1000"
    pair = declared("#record-card[hidden] ~ #workbench #tools", LAPTOP)
    assert pair.get("grid-template-columns") == "repeat(2, minmax(0, 1fr))"


DRAFT_TOOLS = "#record-card:not([hidden]) ~ #workbench #tools"
SAMPLE_REPLIES_UP = ":has(> :is(#sample-correct-button, #sample-confirm-button):not([hidden]))"


def test_a_draft_puts_away_the_sample_voice_and_keeps_the_mute_switch_but_for_a_sample_draft() -> (
    None
):
    """The read-back is spoken while a draft is open, so the way to silence it stays on the screen. In a
    sample draft the two sample replies keep the places they had (the mute tile is not drawn above them)."""
    hiding = [", ".join(group) for _, group, body in style_rules() if body.get("display") == "none"]
    in_draft = [selector for selector in hiding if selector.startswith(DRAFT_TOOLS)]
    assert any(f"{DRAFT_TOOLS} > #sample-button" in selector for selector in in_draft), (
        "the sample voice is put away in a draft"
    )
    expected = f"{DRAFT_TOOLS}{SAMPLE_REPLIES_UP} > #mute-toggle"
    assert any(expected in selector for selector in in_draft), (
        "a sample draft puts the mute tile away"
    )
    for selector in in_draft:
        assert "> #mute-toggle" not in selector.replace(expected, ""), (
            f"the mute switch is hidden by more than a sample draft: {selector}"
        )
    box = [selector for selector in in_draft if ":not(:has(" in selector]
    assert len(box) == 1 and "#mute-toggle" in box[0], (
        "the tools box stays while the mute switch is in it"
    )
    tile = declared(f"{DRAFT_TOOLS} > #mute-toggle")
    assert tile.get("border-color") == "var(--edge)" and tile.get("border-width") == "1px", (
        "in a draft the mute switch has the edge of the tiles of the rail"
    )
    assert "order" not in tile, "DOM order is visual order (tests/unit/test_decision_bar.py)"


def test_the_buttons_keep_the_48px_target() -> None:
    assert declared("button").get("min-height") == "var(--target)"
    for _, selectors, body in style_rules():
        if any(s.startswith("#capture") or s.startswith("#mute-toggle") for s in selectors):
            assert "min-height" not in body, selectors
