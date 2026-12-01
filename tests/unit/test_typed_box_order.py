"""The typed box sits after the record card, in its own section of the workbench, with the same ids and markup.

It used to sit in #capture, about one and a half screens above the buttons it belongs to. It is now the second
section of #workbench (after #capture), and #workbench comes right after the record card and before the
households. It must stay outside the card (it is there before any draft too), keep its ids and its
label/span/small markup, and come after the card in the markup so the reading order and the tab order equal
the visual order.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import declared, index_html, parse_page, style_rules

TYPED_PARTS = ("typed-input", "typed-submit")
TABLET = "@media (min-width: 600px)"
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


def test_the_typed_box_is_a_section_of_the_workbench_between_the_card_and_the_households() -> None:
    page = parse_page()
    section = page.by_id("typed")
    assert section.tag == "section"
    workbench = page.by_id("workbench")
    assert section.parent is workbench
    main = page.by_id("record-card").parent
    assert main is not None and main.tag == "main"
    assert workbench.parent is main
    order = [c.attrs.get("id") for c in main.children]
    assert (
        order.index("record-card") + 1 == order.index("workbench") < order.index("household-list")
    )
    inside_workbench = [c.attrs.get("id") for c in workbench.children]
    assert inside_workbench.index("capture") < inside_workbench.index("typed")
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


def test_the_typed_section_is_a_grid_whose_row_cannot_push_the_page_wide() -> None:
    assert declared("#typed").get("display") == "grid"
    row = declared(".typed-row")
    assert row.get("display") == "grid"
    assert row.get("grid-template-columns") == "minmax(0, 1fr)", "one column that can shrink"
    assert declared("#typed-input").get("width") == "100%", "the box fills its column"


def test_from_600px_up_the_input_and_the_button_share_a_row_unless_a_draft_is_open() -> None:
    assert declared(".typed-row", TABLET).get("grid-template-columns") == "minmax(0, 1fr) auto"
    open_draft = declared("#record-card:not([hidden]) ~ #workbench .typed-row")
    assert open_draft.get("grid-template-columns") == "minmax(0, 1fr)", "narrow panel: stacked"


def test_no_rule_reorders_the_page_with_css_order_but_the_bp_row_on_a_small_screen() -> None:
    """The typed box, the card and the households keep the order of the markup: the one rule with `order`
    is the BP row's on a small screen (R2-2), and nothing else in the page is moved by it."""
    ordered = [(media, selectors) for media, selectors, body in style_rules() if "order" in body]
    assert ordered == [
        (
            "@media (max-width: 599px), (max-height: 560px) and (min-width: 600px)",
            ['#record-bp[data-status="amber"]', '#record-bp[data-source="correction"]'],
        )
    ], "DOM order must equal visual order"
