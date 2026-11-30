"""The decision bar: Listen, Stop, Save, Change and Cancel stay on screen while the record is long.

The buttons of the record card sit in one bar. From 600 px up the bar is pinned to the bottom of the
window while the card is on screen (position sticky, so it stops at the end of the card); below 600 px it
stays in the flow, because the full-width buttons stack there. One line above the buttons repeats the
status text so the instruction is next to them. Cancel is set apart at the end with less emphasis.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
VOID_TAGS = {"meta", "link", "input", "br", "hr", "img", "source", "area", "base", "col", "wbr"}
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


@dataclass(eq=False)
class Element:
    tag: str
    attrs: dict[str, str | None]
    parent: Element | None
    children: list[Element] = field(default_factory=list)

    def walk(self) -> list[Element]:
        return [self, *(d for c in self.children for d in c.walk())]


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.elements: list[Element] = []
        self._open: list[Element] = []

    def handle_starttag(self, tag, attrs):
        parent = self._open[-1] if self._open else None
        element = Element(tag, dict(attrs), parent)
        if parent is not None:
            parent.children.append(element)
        self.elements.append(element)
        if tag not in VOID_TAGS:
            self._open.append(element)

    def handle_endtag(self, tag):
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index].tag == tag:
                del self._open[index:]
                return


def _page() -> _Tree:
    tree = _Tree()
    tree.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    return tree


def _by_id(tree: _Tree, element_id: str) -> Element:
    found = [e for e in tree.elements if e.attrs.get("id") == element_id]
    assert len(found) == 1, f"#{element_id} is on the page {len(found)} times"
    return found[0]


def _declarations(body: str) -> dict[str, str]:
    found = {}
    for declaration in body.split(";"):
        name, _, value = declaration.partition(":")
        if value.strip():
            found[name.strip()] = value.strip()
    return found


def _blocks(
    text: str, media: str | None = None
) -> list[tuple[str | None, list[str], dict[str, str]]]:
    """Every style rule as (the @media it sits in, its selectors, its declarations)."""
    found = []
    at = 0
    while (start := text.find("{", at)) >= 0:
        prelude = " ".join(text[at:start].split())
        depth, end = 1, start + 1
        while depth:
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        inner = text[start + 1 : end - 1]
        if prelude.startswith("@media"):
            found.extend(_blocks(inner, prelude))
        elif not prelude.startswith("@"):
            selectors = [" ".join(part.split()) for part in prelude.split(",")]
            found.append((media, selectors, _declarations(inner)))
        at = end
    return found


def _rules() -> list[tuple[str | None, list[str], dict[str, str]]]:
    css = (STATIC / "styles.css").read_text(encoding="utf-8")
    return _blocks(re.sub(r"/\*.*?\*/", "", css, flags=re.S))


def _declared(selector: str, media: str | None = None) -> dict[str, str]:
    """The declarations of every rule whose selector list holds `selector`, in the given @media (or none)."""
    merged: dict[str, str] = {}
    for block_media, selectors, body in _rules():
        if block_media == media and selector in selectors:
            merged.update(body)
    return merged


def test_the_buttons_are_in_one_bar_that_is_a_direct_child_of_the_card_below_the_alert() -> None:
    tree = _page()
    card = _by_id(tree, "record-card")
    bar = _by_id(tree, "decision-bar")
    assert bar.parent is card
    assert card.children.index(_by_id(tree, "card-alert")) < card.children.index(bar)
    inside = {e.attrs.get("id") for e in bar.walk()}
    for name in BAR_BUTTONS:
        assert name in inside, f"#{name} is not in the bar"


def test_the_bar_keeps_every_button_and_adds_no_second_id() -> None:
    tree = _page()
    ids = [e.attrs["id"] for e in tree.elements if e.attrs.get("id")]
    assert len(ids) == len(set(ids))
    for name in BAR_BUTTONS:
        assert _by_id(tree, name).tag == "button"


def test_the_status_mirror_is_the_first_line_of_the_bar_and_hidden_from_screen_readers() -> None:
    tree = _page()
    bar = _by_id(tree, "decision-bar")
    mirror = _by_id(tree, "status-mirror")
    assert bar.children[0] is mirror
    assert mirror.attrs.get("aria-hidden") == "true"
    assert "role" not in mirror.attrs and "aria-live" not in mirror.attrs, (
        "the real #status is the live region"
    )
    assert "data-i18n" not in mirror.attrs, "its text is copied from #status, not looked up"


def test_cancel_is_the_last_thing_in_the_bar_and_set_apart_with_less_emphasis() -> None:
    tree = _page()
    bar = _by_id(tree, "decision-bar")
    cancel = _by_id(tree, "cancel-draft")
    assert bar.children[-1] is cancel
    rule = _declared("#cancel-draft")
    assert rule.get("margin-inline-start") == "auto", "Cancel is pushed to the far end"
    assert rule.get("font-weight") == "400", "less emphasis than the bold buttons"
    assert rule.get("min-height", "var(--target)") == "var(--target)", "the 48 px target stays"
    assert rule.get("min-width", "var(--target)") == "var(--target)"


def test_from_600px_up_the_bar_is_pinned_to_the_bottom_with_a_background_and_a_top_border() -> None:
    pinned = _declared("#decision-bar", WIDE)
    assert pinned.get("position") == "sticky"
    assert pinned.get("bottom") == "0"
    assert pinned.get("background") == "var(--bg)"
    assert pinned.get("border-top", "").startswith("2px solid")
    assert int(pinned.get("z-index", "0")) >= 1


def test_below_600px_the_bar_stays_in_the_flow() -> None:
    for media, selectors, body in _rules():
        if "#decision-bar" in selectors and media is None:
            assert "position" not in body, "the base rule must not pin the bar"
    base = _declared("#decision-bar")
    assert base.get("display") == "flex" and base.get("flex-wrap") == "wrap"


def test_the_last_row_and_the_focus_scroll_leave_room_for_the_bar() -> None:
    assert _declared("#record-rows").get("padding-bottom"), "the last row must clear the bar"
    assert _declared("html", WIDE).get("scroll-padding-bottom"), (
        "a focused control must not hide under the bar"
    )
    assert _declared("#card-alert").get("scroll-margin-bottom"), (
        "a failed save is brought above the bar"
    )


def test_the_mirror_is_one_line_from_600px_up() -> None:
    wide = _declared("#status-mirror", WIDE)
    assert wide.get("white-space") == "nowrap"
    assert wide.get("text-overflow") == "ellipsis"


def test_the_danger_banner_keeps_its_place_and_its_look() -> None:
    tree = _page()
    main = _by_id(tree, "danger-banner").parent
    assert main is not None and main.tag == "main"
    order = [c.attrs.get("id") for c in main.children]
    assert order.index("transcript") < order.index("danger-banner") < order.index("record-card")
    for media, selectors, body in _rules():
        if "#danger-banner" in selectors:
            assert (
                not {"position", "order", "z-index", "font-size", "opacity", "display"}
                & body.keys()
            ), (
                media,
                body,
            )


def test_no_rule_reorders_the_page_with_css_order() -> None:
    assert all("order" not in body for _, _, body in _rules()), "DOM order must equal visual order"
