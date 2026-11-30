"""The decision bar: Listen, Stop, Save, Change and Cancel stay on screen while the record is long.

The buttons of the record card sit in one bar. From 600 px up the bar is pinned to the bottom of the
window while the card is on screen (position sticky, so it stops at the end of the card); below 600 px it
stays in the flow, because the full-width buttons stack there. One line above the buttons repeats the
status text so the instruction is next to them. Cancel is set apart at the end with less emphasis.
"""

from __future__ import annotations

from tests.helpers.page_markup import declared, parse_page, style_rules

WIDE = "@media (min-width: 600px)"
BAR_BUTTONS = (
    "readback-play",
    "stop-button",
    "confirm-button",
    "correct-button",
    "sample-correct-button",
    "sample-confirm-button",
    "cancel-draft",
)
BANNER_LAYOUT_PROPERTIES = {"position", "order", "z-index", "font-size", "opacity", "display"}


def test_the_buttons_are_in_one_bar_that_is_a_direct_child_of_the_card_below_the_alert() -> None:
    page = parse_page()
    card = page.by_id("record-card")
    bar = page.by_id("decision-bar")
    assert bar.parent is card
    assert card.children.index(page.by_id("card-alert")) < card.children.index(bar)
    inside = {e.attrs.get("id") for e in bar.walk()}
    for name in BAR_BUTTONS:
        assert name in inside, f"#{name} is not in the bar"


def test_the_bar_keeps_every_button_and_adds_no_second_id() -> None:
    page = parse_page()
    ids = [e.attrs["id"] for e in page.elements if e.attrs.get("id")]
    assert len(ids) == len(set(ids))
    for name in BAR_BUTTONS:
        assert page.by_id(name).tag == "button"


def test_the_status_mirror_is_the_first_line_of_the_bar_and_hidden_from_screen_readers() -> None:
    page = parse_page()
    mirror = page.by_id("status-mirror")
    assert page.by_id("decision-bar").children[0] is mirror
    assert mirror.attrs.get("aria-hidden") == "true"
    assert "role" not in mirror.attrs and "aria-live" not in mirror.attrs, (
        "the real #status is the live region"
    )
    assert "data-i18n" not in mirror.attrs, "its text is copied from #status, not looked up"


def test_cancel_is_the_last_thing_in_the_bar_and_set_apart_with_less_emphasis() -> None:
    page = parse_page()
    assert page.by_id("decision-bar").children[-1] is page.by_id("cancel-draft")
    rule = declared("#cancel-draft")
    assert rule.get("margin-inline-start") == "auto", "Cancel is pushed to the far end"
    assert rule.get("font-weight") == "400", "less emphasis than the bold buttons"
    assert rule.get("min-height", "var(--target)") == "var(--target)", "the 48 px target stays"
    assert rule.get("min-width", "var(--target)") == "var(--target)"


def test_from_600px_up_the_bar_is_pinned_to_the_bottom_with_a_background_and_a_top_border() -> None:
    pinned = declared("#decision-bar", WIDE)
    assert pinned.get("position") == "sticky"
    assert pinned.get("bottom") == "0"
    assert pinned.get("background") == "var(--bg)"
    assert pinned.get("border-top", "").startswith("2px solid")
    assert int(pinned.get("z-index", "0")) >= 1


def test_below_600px_the_bar_stays_in_the_flow() -> None:
    for media, selectors, body in style_rules():
        if "#decision-bar" in selectors and media is None:
            assert "position" not in body, "the base rule must not pin the bar"
    base = declared("#decision-bar")
    assert base.get("display") == "flex" and base.get("flex-wrap") == "wrap"


def test_the_last_row_and_the_focus_scroll_leave_room_for_the_bar() -> None:
    assert declared("#record-rows").get("padding-bottom"), "the last row must clear the bar"
    assert declared("html", WIDE).get("scroll-padding-bottom"), (
        "a focused control must not hide under the bar"
    )
    assert declared("#card-alert").get("scroll-margin-bottom"), (
        "a failed save is brought above the bar"
    )


def test_the_mirror_is_one_line_from_600px_up() -> None:
    wide = declared("#status-mirror", WIDE)
    assert wide.get("white-space") == "nowrap"
    assert wide.get("text-overflow") == "ellipsis"


def test_the_danger_banner_keeps_its_place_and_its_look() -> None:
    page = parse_page()
    main = page.by_id("danger-banner").parent
    assert main is not None and main.tag == "main"
    order = [c.attrs.get("id") for c in main.children]
    assert order.index("transcript") < order.index("danger-banner") < order.index("record-card")
    for media, selectors, body in style_rules():
        if "#danger-banner" in selectors:
            assert not BANNER_LAYOUT_PROPERTIES & body.keys(), (media, body)


def test_no_rule_reorders_the_page_with_css_order() -> None:
    assert all("order" not in body for _, _, body in style_rules()), (
        "DOM order must equal visual order"
    )
