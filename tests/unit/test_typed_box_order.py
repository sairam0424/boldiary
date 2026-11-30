"""The typed box sits after the record card, in its own section, with the same ids and markup.

It used to sit in #capture, about one and a half screens above the buttons it belongs to. It must stay
outside the card (it is there before any draft too), keep its ids and its label/span/small markup, and come
after the card in the markup so the reading order and the tab order equal the visual order.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import declared, index_html, parse_page, style_rules

TYPED_PARTS = ("typed-input", "typed-submit")
WIDE = "@media (min-width: 900px)"
SPAN_THEN_SMALL = (
    r'<span data-i18n="{key}">[^<]+</span><small class="gloss" lang="en">[^<]+</small>'
)


def test_the_record_card_comes_before_the_typed_box_in_the_markup() -> None:
    page = parse_page()
    assert (
        page.position("record-card") < page.position("typed-input") < page.position("typed-submit")
    )


def test_every_id_is_still_on_the_page_exactly_once() -> None:
    page = parse_page()
    ids = [e.attrs["id"] for e in page.elements if e.attrs.get("id")]
    assert len(ids) == len(set(ids))
    assert page.by_id("typed-input").tag == "textarea"
    assert page.by_id("typed-submit").tag == "button"


def test_the_typed_box_is_its_own_section_between_the_card_and_the_households() -> None:
    page = parse_page()
    section = page.by_id("typed")
    assert section.tag == "section"
    main = page.by_id("record-card").parent
    assert main is not None and main.tag == "main"
    assert section.parent is main
    order = [c.attrs.get("id") for c in main.children]
    assert order.index("record-card") + 1 == order.index("typed") < order.index("household-list")
    inside = {e.attrs.get("id") for e in section.walk()}
    assert set(TYPED_PARTS) <= inside
    assert [e.attrs.get("for") for e in section.walk() if e.tag == "label"] == ["typed-input"]


def test_the_typed_box_is_neither_in_the_capture_area_nor_in_the_card() -> None:
    page = parse_page()
    label = next(
        e for e in page.elements if e.tag == "label" and e.attrs.get("for") == "typed-input"
    )
    for element in (
        page.by_id("typed"),
        page.by_id("typed-input"),
        page.by_id("typed-submit"),
        label,
    ):
        parents = {a.attrs.get("id") for a in element.ancestors()}
        assert "capture" not in parents, element.tag
        assert "record-card" not in parents, element.tag


def test_the_label_and_the_button_keep_their_span_then_small_markup_and_test_ids() -> None:
    html = index_html()
    assert re.search(SPAN_THEN_SMALL.format(key=r"typed\.label"), html)
    assert re.search(SPAN_THEN_SMALL.format(key=r"typed\.submit"), html)
    page = parse_page()
    assert [c.tag for c in page.by_id("typed-submit").children] == ["span", "small"]
    for name in TYPED_PARTS:
        assert page.by_id(name).attrs.get("data-testid") == name


def test_the_typed_section_is_a_capped_grid_that_starts_at_the_left() -> None:
    rule = declared("#typed")
    assert rule.get("display") == "grid"
    assert rule.get("width") == "min(100%, 40rem)"
    assert rule.get("justify-self") == "start"


def test_on_a_wide_screen_the_typed_section_takes_a_row_of_the_grid() -> None:
    assert declared("main > #typed", WIDE).get("grid-column") == "1 / -1"


def test_no_rule_reorders_the_page_with_css_order() -> None:
    assert all("order" not in body for _, _, body in style_rules()), (
        "DOM order must equal visual order"
    )
