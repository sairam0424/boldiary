"""Messages must appear where she is looking.

The toast used to be the last element of the page, below both lists, and a failed save wrote only to
the banner at the top. The toast is now a fixed layer at the top of the window (the confirmation of a save
is the exception: it stands in the flow under the households), and the pinned bar of the record card
holds an alert of its own over its buttons. The ids, roles and the hidden start of every message
element stay (the other tests of the page pin them). Every notice of the page, the card alert included, is
one slate-blue family (`--notice-*`), never red: red is kept for the danger banner, and the card alert
is told apart by a heavier border instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from tests.helpers.page_markup import declared, style_rules

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
VOID_TAGS = {"meta", "link", "input", "br", "hr", "img", "source", "area", "base", "col", "wbr"}
RULE = re.compile(r"(?P<selector>[^{}]+)\{(?P<body>[^{}]*)\}")


@dataclass(eq=False)
class Element:
    tag: str
    attrs: dict[str, str | None]
    parent: Element | None
    children: list[Element] = field(default_factory=list)

    def has_id(self, element_id: str) -> bool:
        return self.attrs.get("id") == element_id or any(
            c.has_id(element_id) for c in self.children
        )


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


def _rules() -> dict[str, dict[str, str]]:
    text = re.sub(r"/\*.*?\*/", "", (STATIC / "styles.css").read_text(encoding="utf-8"), flags=re.S)
    found: dict[str, dict[str, str]] = {}
    for match in RULE.finditer(text):
        selector = " ".join(match["selector"].split())
        if selector.startswith("@") or selector in found:
            continue
        body = {}
        for declaration in match["body"].split(";"):
            name, _, value = declaration.partition(":")
            if value.strip():
                body[name.strip()] = value.strip()
        found[selector] = body
    return found


def test_the_pinned_bar_has_an_alert_of_its_own_over_its_buttons() -> None:
    tree = _page()
    alert = _by_id(tree, "card-alert")
    assert alert.attrs.get("data-testid") == "card-alert"
    assert alert.attrs.get("role") == "alert"
    assert "hidden" in alert.attrs
    bar = _by_id(tree, "decision-bar")
    assert alert.parent is bar, "the alert is not a direct child of the pinned bar"
    assert bar.parent is _by_id(tree, "record-card")
    buttons = next(i for i, part in enumerate(bar.children) if part.has_id("confirm-button"))
    assert bar.children.index(alert) < buttons, "the alert is not over the row of buttons"


def test_the_alert_has_no_dictionary_key_of_its_own() -> None:
    assert "data-i18n" not in _by_id(_page(), "card-alert").attrs


def test_the_banner_and_the_toast_keep_their_ids_roles_and_hidden_start() -> None:
    tree = _page()
    for element_id, role in (("error-banner", "alert"), ("toast", "status")):
        attrs = _by_id(tree, element_id).attrs
        assert attrs.get("role") == role, element_id
        assert attrs.get("data-testid") == element_id, element_id
        assert "hidden" in attrs, element_id


def test_the_toast_is_a_fixed_layer_at_the_top_of_the_window() -> None:
    toast = _rules()["#toast"]
    assert toast.get("position") == "fixed"
    assert toast.get("top") is not None
    assert toast.get("left") == "50%"
    assert toast.get("transform") == "translateX(-50%)"
    assert toast.get("max-width") == "min(32rem, 92vw)"
    assert toast.get("width") == "max-content", (
        "left 50% alone would wrap the text at half the window"
    )
    assert int(toast.get("z-index", "0")) >= 20


def test_the_toast_is_no_longer_a_grid_row() -> None:
    css = (STATIC / "styles.css").read_text(encoding="utf-8")
    assert "main > #toast" not in css


def test_the_card_alert_is_styled_with_the_notice_tokens_and_is_never_red() -> None:
    alert = declared("#card-alert")
    assert alert.get("color") == "var(--notice-fg)"
    assert alert.get("background") == "var(--notice-bg)"
    assert "var(--notice-edge)" in alert.get("border", "")
    assert alert.get("border-width") == "3px", "the heaviest notice is told apart by its weight"
    for _, selectors, body in style_rules():
        if any(selector.startswith("#card-alert") for selector in selectors):
            assert "--danger" not in " ".join(body.values()), (selectors, body)
