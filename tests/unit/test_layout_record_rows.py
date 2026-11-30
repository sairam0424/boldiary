"""The record rows are two columns wide from 900 px up, with a heard quote and its source on one line.

The card was about 795 px tall for six rows (up to twelve are possible), so the banner and the buttons were
never on one screen. Two columns, and the quote and the source side by side, make it about 300 px shorter.
Phones keep one column of blocks, so every rule sits in the wide block. The rows keep their markup, so the
text a row holds (and what a test reads from it) is the same; the dot between quote and source is generated
content, which is not text.
"""

from __future__ import annotations

from tests.helpers.page_markup import declared, style_rules

WIDE = "@media (min-width: 900px)"
SEPARATOR = "#record-rows .quote + .source::before"


def test_the_rows_are_two_equal_columns_that_cannot_push_the_page_wide() -> None:
    assert declared("#record-rows", WIDE).get("grid-template-columns") == (
        "repeat(2, minmax(0, 1fr))"
    )


def test_the_quote_and_the_source_run_on_one_line() -> None:
    assert declared("#record-rows .quote", WIDE).get("display") == "inline"
    assert declared("#record-rows .source", WIDE).get("display") == "inline"


def test_a_dot_separates_the_quote_from_a_source_that_follows_it() -> None:
    rule = declared(SEPARATOR, WIDE)
    assert rule.get("content") == '"\\00b7"', "an adjacent quote and source need a middle dot"
    assert rule.get("margin-inline"), "the dot needs room on both sides"


def test_a_source_without_a_quote_gets_no_separator() -> None:
    selectors = [s for _, group, _ in style_rules() for s in group if "::before" in s]
    assert SEPARATOR in selectors
    assert "#record-rows .source::before" not in selectors


def test_phones_keep_one_column_of_blocks() -> None:
    assert "grid-template-columns" not in declared("#record-rows")
    for name in ("#record-rows .quote", "#record-rows .source"):
        assert "display" not in declared(name), name
    for media, selectors, body in style_rules():
        if SEPARATOR in selectors:
            assert media == WIDE, "the separator must not appear on a phone"
            assert "content" in body


def test_the_rows_keep_their_marks_and_the_flash() -> None:
    row = declared("#record-rows > div")
    assert row.get("border-left") == "6px solid var(--ok)"
    assert "display" not in row, "a row stays a block, it only shares the grid"
    assert declared("#record-rows > div.flash").get("outline") == "3px solid var(--focus)"
    assert declared("#record-rows").get("padding-bottom"), "the last row must clear the bar"
