"""The record rows are a checklist: one column on a phone, two from 600 px, three from 1100 px while a draft is open.

The card was about 795 px tall for six rows (up to twelve are possible), so the banner and the buttons were
never on one screen. Each row is a small grid of its own: the mark, the label, the source chip and the BP
button on the header line, the value under it, then the heard words on a line of their own. The chip sits on
the header line, so the heard words and the source never share a line and need no separator between them
(on a short landscape screen the chip drops beside the quote to save height; that case is not pinned here).
The four states of a row (heard, unsure, not recorded, corrected) differ by line style and icon, never by
colour alone. The rows keep their markup, so the text a row holds (and what a test reads from it) is the same.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import declared, style_rules

TABLET = "@media (min-width: 600px)"
LAPTOP = "@media (min-width: 1100px)"
OPEN_ROWS = "main:has(#record-card:not([hidden])) #record-rows"
ROW = "#record-rows > div"
LINE_STYLES = {"solid", "dashed", "dotted", "double"}
ROW_PARTS = (
    "#record-rows dt",
    "#record-rows .source",
    "#record-rows dd:not([class])",
    "#record-rows .unsure",
    "#record-rows .quote",
    "#record-rows .hint",
    "#record-rows .row-fix",
)


def _grid_row(selector: str) -> str | None:
    return declared(selector).get("grid-row")


def _mark(row_selector: str) -> tuple[str | None, str | None]:
    """The line style and the icon a row state carries: the two cues that are not a colour."""
    border = declared(row_selector).get("border", "").split()
    style = next((word for word in border if word in LINE_STYLES), None)
    return style, declared(f"{row_selector}::before").get("--icon")


def test_the_rows_are_one_two_or_three_equal_columns_that_cannot_push_the_page_wide() -> None:
    assert declared("#record-rows").get("grid-template-columns") == "minmax(0, 1fr)"
    assert declared("#record-rows", TABLET).get("grid-template-columns") == (
        "repeat(2, minmax(0, 1fr))"
    )
    assert declared(OPEN_ROWS, LAPTOP).get("grid-template-columns") == "repeat(3, minmax(0, 1fr))"


def test_the_chip_is_in_the_header_line_and_the_heard_words_have_a_line_of_their_own() -> None:
    header = _grid_row("#record-rows dt")
    assert header == _grid_row("#record-rows .source") == "1"
    value = _grid_row("#record-rows dd:not([class])")
    quote = _grid_row("#record-rows .quote")
    assert value is not None and quote is not None
    assert int(quote) > int(value) > int(header), "the heard words come under the value"
    others = [_grid_row(part) for part in ROW_PARTS if part != "#record-rows .quote"]
    assert quote not in others, "another part of the row shares the line of the heard words"


def test_the_source_is_a_grey_pill_so_it_cannot_be_read_as_part_of_the_quote() -> None:
    source = declared("#record-rows .source")
    assert "border" not in source, "no outline: it must not compete with the value"
    assert source.get("border-radius") == "999px"
    assert source.get("background") == "var(--surface)" and source.get("color") == "var(--muted)"
    assert source.get("font-size") == "16px", "the type floor"
    assert source.get("font-weight") in {"400", "500"}, "regular, not bold"


def test_each_part_has_its_own_grid_row_so_a_missing_part_moves_nothing() -> None:
    selectors = [s for _, group, _ in style_rules() for s in group]
    assert not [s for s in selectors if ".quote + " in s or ".quote ~ " in s]
    for part in ROW_PARTS:
        assert _grid_row(part), f"{part} has no grid row of its own"


def test_phones_keep_one_column_of_blocks() -> None:
    assert declared("#record-rows").get("grid-template-columns") == "minmax(0, 1fr)"
    for media, selectors, body in style_rules():
        if not any(s.endswith("#record-rows") for s in selectors):
            continue
        if "repeat(" in body.get("grid-template-columns", ""):
            width = re.fullmatch(r"@media \(min-width: (\d+)px\)", media or "")
            assert width and int(width[1]) >= 600, f"{media}: more columns on a phone"


def test_the_rows_keep_their_marks_and_the_flash() -> None:
    assert declared(ROW).get("border-left") == "4px solid var(--edge)"
    marks = {
        "heard": _mark(ROW),
        "unsure or missing but expected": _mark(f'{ROW}[data-status="amber"]'),
        "not recorded": _mark(f'{ROW}[data-status="none"]'),
        "corrected": _mark(f'{ROW}[data-source="correction"]'),
    }
    for name, (style, icon) in marks.items():
        assert style and icon, f"the {name} row has no line style or no icon"
    assert len(set(marks.values())) == len(marks), f"two states look alike: {marks}"
    for needs_a_look in ("unsure or missing but expected", "not recorded"):
        assert marks[needs_a_look][0] != marks["heard"][0], f"{needs_a_look}: the plain line"
    assert declared(f"{ROW}.flash").get("outline") == "3px solid var(--focus)"
