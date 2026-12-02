"""The decision bar: Save and the open-items line stay on screen while the record is long.

The bar holds the failed-save notice and its button (`#card-alert`, `#save-retry`, both shown only while a save
has failed or been refused) and two controls, `#open-items` and `#confirm-button`. Listen, Stop, Change and Cancel stand in
`#draft-actions` and the sample buttons in `#tools`, both inside `#workbench`. The bar is pinned to the
bottom of the window at every width (position sticky, so it stops at the end of the card). One line above
it, in the card, repeats the status text so the instruction is next to the buttons. Rows and the BP button
carry a scroll margin as tall as the bar, so a row scrolled into view is never under it. Cancel is set
apart at the end of the draft actions with less emphasis.
"""

from __future__ import annotations

from tests.helpers.page_markup import Element, declared, parse_page, style_rules

WIDE = "@media (min-width: 600px)"
SMALL_SCREENS = "@media (max-width: 599px), (max-height: 560px) and (min-width: 600px)"
BP_ROW_FIRST = ['#record-bp[data-status="amber"]', '#record-bp[data-source="correction"]']
# The seven buttons that used to stand in the bar; each now has exactly one home, see BAR_CHILDREN,
# DRAFT_ACTION_BUTTONS and TOOL_BUTTONS.
BAR_BUTTONS = (
    "readback-play",
    "stop-button",
    "confirm-button",
    "correct-button",
    "sample-correct-button",
    "sample-confirm-button",
    "cancel-draft",
)
BAR_CHILDREN = ("card-alert", "save-retry", "open-items", "confirm-button")
DRAFT_ACTION_BUTTONS = ("readback-play", "stop-button", "correct-button", "cancel-draft")
TOOL_BUTTONS = ("sample-button", "mute-toggle", "sample-correct-button", "sample-confirm-button")
# The banner is neither moved nor faded: the redesign gave it a grid display and a minimum height, so
# those two are no longer pinned; what keeps it first in the page and on top is.
BANNER_LAYOUT_PROPERTIES = {"position", "order", "z-index", "font-size", "opacity"}


def _ids(element: Element) -> set[str | None]:
    return {e.attrs.get("id") for e in element.walk()}


def test_the_bar_holds_the_failed_save_notice_over_save_and_the_open_items_line() -> None:
    page = parse_page()
    card = page.by_id("record-card")
    bar = page.by_id("decision-bar")
    assert bar.parent is card
    assert page.by_id("card-alert").parent is bar, "the notice stands in the pinned bar"
    assert [c.attrs.get("id") for c in bar.children] == list(BAR_CHILDREN)
    workbench = page.by_id("workbench")
    actions = page.by_id("draft-actions")
    tools = page.by_id("tools")
    assert actions.parent is workbench
    assert tools.parent is workbench
    assert [c.attrs.get("id") for c in actions.children if c.tag == "button"] == list(
        DRAFT_ACTION_BUTTONS
    )
    assert [c.attrs.get("id") for c in tools.children if c.tag == "button"] == list(TOOL_BUTTONS)
    homes = (_ids(bar), _ids(actions), _ids(tools))
    for name in BAR_BUTTONS:
        assert sum(name in ids for ids in homes) == 1, f"#{name} is not in exactly one place"


def test_the_bar_keeps_every_button_and_adds_no_second_id() -> None:
    page = parse_page()
    ids = [e.attrs["id"] for e in page.elements if e.attrs.get("id")]
    assert len(ids) == len(set(ids))
    for name in BAR_BUTTONS:
        assert page.by_id(name).tag == "button"


def test_the_status_mirror_is_the_line_above_the_bar_and_hidden_from_screen_readers() -> None:
    page = parse_page()
    card = page.by_id("record-card")
    mirror = page.by_id("status-mirror")
    assert mirror.parent is card
    at = card.children.index(mirror)
    assert card.children[at + 1] is page.by_id("decision-bar")
    bar = page.by_id("decision-bar")
    assert bar.children[1] is page.by_id("save-retry"), (
        "the button that saves again follows the alert"
    )
    assert mirror.attrs.get("aria-hidden") == "true"
    assert "role" not in mirror.attrs and "aria-live" not in mirror.attrs, (
        "the real #status is the live region"
    )
    assert "data-i18n" not in mirror.attrs, "its text is copied from #status, not looked up"


def test_cancel_is_the_last_of_the_draft_actions_and_one_of_the_quiet_tiles() -> None:
    page = parse_page()
    assert page.by_id("draft-actions").children[-1] is page.by_id("cancel-draft")
    quiet = declared("#draft-actions button")
    assert quiet.get("font-weight") == "500", "less emphasis than the bold buttons"
    assert quiet.get("border-width") == "1px", "a light edge, not the 2 px outline of a main button"
    assert int(quiet["min-height"].removesuffix("px")) >= 48, "the 48 px target stays"
    own = declared("#cancel-draft")
    assert "border-color" not in own and "background" not in own, (
        "it is boxed like the others, not set apart"
    )
    assert own.get("min-width", "var(--target)") == "var(--target)"


def test_the_bar_is_pinned_to_the_bottom_with_a_background_and_a_top_border() -> None:
    pinned = declared("#decision-bar")
    assert pinned.get("position") == "sticky"
    assert pinned.get("bottom") == "0"
    assert pinned.get("background") == "var(--bg)"
    assert pinned.get("border-top", "").startswith("2px solid")
    assert int(pinned.get("z-index", "0")) >= 1


def test_no_width_lets_the_bar_fall_back_into_the_flow() -> None:
    for media, selectors, body in style_rules():
        if "#decision-bar" in selectors:
            assert body.get("position", "sticky") == "sticky", (media, body)
    base = declared("#decision-bar")
    assert base.get("display") == "flex" and base.get("flex-direction") == "column", (
        "on a phone the two buttons stack"
    )
    assert declared("#decision-bar", WIDE).get("flex-direction") == "row"


def test_the_rows_and_the_bp_button_leave_room_for_the_bar_when_scrolled_into_view() -> None:
    assert declared(":root").get("--bar-h"), "the clearance token is not declared"
    assert declared(":root", WIDE).get("--bar-h"), "the bar is shorter in a row, so is the token"
    for selector in ("#record-rows > div", "#record-rows .row-fix"):
        margin = declared(selector).get("scroll-margin-bottom", "")
        assert "var(--bar-h)" in margin, f"{selector} does not clear the bar"


def test_the_mirror_adds_nothing_to_the_pinned_bar_and_takes_no_room_when_empty() -> None:
    page = parse_page()
    assert page.by_id("status-mirror") not in page.by_id("decision-bar").walk()
    assert "position" not in declared("#status-mirror"), "the mirror is not pinned itself"
    assert declared("#status-mirror:empty").get("display") == "none"


def test_the_danger_banner_keeps_its_place_and_its_look() -> None:
    page = parse_page()
    main = page.by_id("danger-banner").parent
    assert main is not None and main.tag == "main"
    order = [c.attrs.get("id") for c in main.children]
    assert (
        order.index("topbar")
        < order.index("danger-banner")
        < order.index("record-card")
        < order.index("workbench")
    )
    for media, selectors, body in style_rules():
        if "#danger-banner" in selectors:
            assert not BANNER_LAYOUT_PROPERTIES & body.keys(), (media, body)


def test_no_rule_reorders_the_page_with_css_order_but_the_bp_row_on_a_small_screen() -> None:
    """DOM order is visual order everywhere, with one exception: on a small screen the BP row, when it is
    missing, doubtful or just corrected, is the first row under the banner (R2-2). It is the only rule with
    `order`, it is in the small-screen media only, and `reading-flow` makes the keyboard and a screen
    reader follow the eye where the browser supports it; the markup itself is not reordered."""
    ordered = [
        (media, selectors, body) for media, selectors, body in style_rules() if "order" in body
    ]
    assert len(ordered) == 1, f"more than one rule reorders the page: {ordered}"
    media, selectors, body = ordered[0]
    assert media == SMALL_SCREENS
    assert selectors == BP_ROW_FIRST
    assert body["order"] == "-1"
    assert declared("#record-rows", SMALL_SCREENS).get("reading-flow") == "grid-order"
