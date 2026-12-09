"""The rule the browser test of the offline pill uses for what the pill's own row may move.

`#offline-ok` is drawn only while the line is offline. It is a new box in the wrapping flex row
`#status-pills`, so at a narrow width it wraps onto a row of its own and the blocks after that strip (the engine
report, the note) move down by that row. The three browser tests of the offline NOTICE (`test_ui_idle_fit.py`,
`test_ui_phone_header.py`, `test_ui_notice_clear.py`) hold the pill shown in both snapshots and keep the strict
rule of at most 1 px at every width; the pill's own appearance is judged in `test_ui_judge_pill.py` with
`offline_shift_failures`. These cases pin the rule itself, with no browser, so a rule that stopped catching a
shift would be seen here:

- every element before the pill, or inside `#status-pills`: at most 1 px either way;
- every element after `#status-pills`: at most 1 px sideways, and down by at least 0 and at most G + 1 px, where
  G is how far the bottom edge of `#status-pills` moved;
- G itself is at most `PILL_ROW_MAX_PX` (one chip row) at every width, `max_growth` being the argument that
  carries the cap;
- when the three chips share one row, G is at most 1 px and the old rule (1 px, every element, both ways)
  applies unchanged. Whether they do is MEASURED on the page (`ONE_ROW_JS`) and passed as `one_row`; a caller
  that passes `None` (the default) gets the viewport rule: one row from 853 px wide;
- a failure names the element and G.

The one-row height of 44 px and the 853 px width are estimates from CSS arithmetic, to be measured in batch 1
(the only chip measured so far is `#demo-chip`, 239.1 x 26 px, in `ux/design/r6/ac-extra-L.json`).
"""

from __future__ import annotations

import inspect

import pytest

from tests.helpers.ui_geometry import (
    ONE_ROW_FROM_PX,
    PILL_ROW_MAX_PX,
    SHIFT_MAX_PX,
    offline_shift_failures,
)

# One chip row and the gap above it: the most the pill's own row may add at a phone width. It is the cap of
# the helper, an estimate from CSS arithmetic (26 px chip + 8 px gap + 10 px slack), to be measured in batch 1.
ROW_PX = float(PILL_ROW_MAX_PX)
PHONE_PX = 390
DEMO_PX = 1280
WIDTHS = [320, 390, 599, 600, 700, 852, 853, 1000, 1280, 1440]


def test_the_strict_width_is_where_the_demo_runs_and_the_old_bound_is_one_pixel() -> None:
    assert ONE_ROW_FROM_PX == 853
    assert SHIFT_MAX_PX == 1


@pytest.mark.parametrize("width", WIDTHS)
def test_nothing_moved_passes_at_every_width(width: int) -> None:
    moves = [("topbar", 0.0, 0.0, False), ("engine-status", 0.0, 0.0, True)]
    assert offline_shift_failures(moves, 0.0, width) == []


@pytest.mark.parametrize("width", [PHONE_PX, DEMO_PX])
@pytest.mark.parametrize(
    ("dx", "dy", "passes"),
    [
        (0.0, 0.0, True),
        (1.0, 1.0, True),
        (-1.0, -1.0, True),
        (1.5, 0.0, False),
        (-1.5, 0.0, False),
        (0.0, 1.5, False),
        (0.0, -1.5, False),
        (0.0, ROW_PX, False),
    ],
)
def test_an_element_before_the_pill_moves_one_pixel_at_most_in_every_direction(
    width: int, dx: float, dy: float, passes: bool
) -> None:
    growth = 0.0 if width >= ONE_ROW_FROM_PX else ROW_PX  # the strip may only grow below 853 px
    failures = offline_shift_failures([("saved-list", dx, dy, False)], growth, width)
    assert (failures == []) is passes, failures


@pytest.mark.parametrize(
    ("dx", "dy", "passes"),
    [
        (0.0, 0.0, True),  # the pill shared a row: nothing below moved
        (0.0, ROW_PX, True),  # the pill's own row: the block below moved exactly by it
        (0.0, ROW_PX + 1.0, True),  # and a pixel of rounding
        (0.0, ROW_PX + 1.5, False),  # more than the pill's row and a pixel
        (0.0, ROW_PX / 2, True),  # less than the row is still inside the bound
        (0.0, -0.5, False),  # a block below never moves up
        (1.0, ROW_PX, True),
        (1.5, ROW_PX, False),  # nor sideways
        (-1.5, ROW_PX, False),
    ],
)
def test_an_element_after_the_status_strip_may_go_down_by_the_growth_and_a_pixel(
    dx: float, dy: float, passes: bool
) -> None:
    failures = offline_shift_failures([("engine-status", dx, dy, True)], ROW_PX, PHONE_PX)
    assert (failures == []) is passes, failures


@pytest.mark.parametrize(
    ("growth", "dy", "passes"),
    [
        (0.0, 1.0, True),
        (0.0, 1.5, False),
        (10.0, 11.0, True),
        (10.0, 11.5, False),
        (30.0, 31.0, True),
    ],
)
def test_the_bound_follows_the_measured_growth_not_a_fixed_number(
    growth: float, dy: float, passes: bool
) -> None:
    failures = offline_shift_failures([("honesty", 0.0, dy, True)], growth, PHONE_PX)
    assert (failures == []) is passes, failures


def test_a_block_that_moves_by_the_growth_fails_when_it_is_before_the_pill() -> None:
    # The footer's own top and everything above it must stay: only what follows the strip may follow its growth.
    failures = offline_shift_failures([("status-zone", 0.0, ROW_PX, False)], ROW_PX, PHONE_PX)
    assert len(failures) == 1


@pytest.mark.parametrize("width", [853, 1000, 1280, 1440])
def test_from_853px_the_old_rule_holds_for_every_element_and_the_strip_may_not_grow(
    width: int,
) -> None:
    assert offline_shift_failures([("engine-status", 0.0, 1.0, True)], 1.0, width) == []
    # a pixel of growth is allowed, but a block below may then move one pixel only, as it always had to
    assert offline_shift_failures([("engine-status", 0.0, 2.0, True)], 1.0, width) != []
    # the strip itself grew by a row: the chips no longer share one
    assert offline_shift_failures([("engine-status", 0.0, ROW_PX, True)], ROW_PX, width) != []
    assert offline_shift_failures([], 1.5, width) != []
    assert offline_shift_failures([], 1.0, width) == []


@pytest.mark.parametrize("width", [320, 390, 599, 600, 700, 852])
def test_below_853px_the_strip_may_grow_by_a_row(width: int) -> None:
    moves = [("engine-status", 0.0, ROW_PX, True), ("honesty", 0.0, ROW_PX, True)]
    assert offline_shift_failures(moves, ROW_PX, width) == []


def test_the_boundary_is_853_and_not_a_pixel_either_side() -> None:
    moves = [("engine-status", 0.0, ROW_PX, True)]
    assert offline_shift_failures(moves, ROW_PX, ONE_ROW_FROM_PX - 1) == []
    assert offline_shift_failures(moves, ROW_PX, ONE_ROW_FROM_PX) != []


def test_a_failure_names_the_element_and_g() -> None:
    failures = offline_shift_failures(
        [("engine-status", 0.0, ROW_PX + 9.0, True), ("saved-list", 0.0, 0.0, False)],
        ROW_PX,
        PHONE_PX,
    )
    assert len(failures) == 1
    assert "engine-status" in failures[0]
    assert f"G = {ROW_PX:.1f}" in failures[0]
    assert "dy 53.0" in failures[0]
    wide = offline_shift_failures([], ROW_PX, DEMO_PX)
    assert len(wide) == 1
    assert "#status-pills" in wide[0] and f"G = {ROW_PX:.1f}" in wide[0]


def test_every_failing_element_is_listed_and_the_good_ones_are_not() -> None:
    moves = [
        ("a", 0.0, 3.0, False),
        ("b", 0.0, 0.0, False),
        ("c", 2.0, ROW_PX, True),
        ("d", 0.0, ROW_PX, True),
    ]
    failures = offline_shift_failures(moves, ROW_PX, PHONE_PX)
    assert [f.split(":")[0] for f in failures] == ["a", "c"]


def test_the_growth_cap_is_one_chip_row_and_row_px_is_that_cap() -> None:
    assert PILL_ROW_MAX_PX == 44
    assert ROW_PX == float(PILL_ROW_MAX_PX)


@pytest.mark.parametrize("width", [320, 360, 390, 599, 600, 700, 852])
def test_below_853px_a_growth_of_one_row_passes_and_two_rows_fail(width: int) -> None:
    one_row = [("engine-status", 0.0, ROW_PX, True), ("honesty", 0.0, ROW_PX, True)]
    two_rows = [("engine-status", 0.0, 2 * ROW_PX, True), ("honesty", 0.0, 2 * ROW_PX, True)]
    assert offline_shift_failures(one_row, ROW_PX, width) == []
    failures = offline_shift_failures(two_rows, 2 * ROW_PX, width)
    # the blocks below followed the strip exactly, so G itself is the one thing over the cap
    assert len(failures) == 1, failures
    assert f"G = {2 * ROW_PX:.1f}" in failures[0]
    assert f"{PILL_ROW_MAX_PX} px" in failures[0]


@pytest.mark.parametrize(
    ("growth", "passes"),
    [(0.0, True), (ROW_PX - 0.5, True), (ROW_PX, True), (ROW_PX + 0.5, False), (2 * ROW_PX, False)],
)
@pytest.mark.parametrize("width", [320, 390, 700])
def test_the_cap_is_on_g_itself_even_when_no_element_moved(
    width: int, growth: float, passes: bool
) -> None:
    assert (offline_shift_failures([], growth, width) == []) is passes


def test_the_cap_is_an_argument_and_defaults_to_one_row() -> None:
    assert offline_shift_failures([], 30.0, PHONE_PX, max_growth=30.0) == []
    assert len(offline_shift_failures([], 30.5, PHONE_PX, max_growth=30.0)) == 1
    assert offline_shift_failures([], ROW_PX, PHONE_PX) == []
    assert len(offline_shift_failures([], ROW_PX + 0.5, PHONE_PX)) == 1
    # a higher cap is only there when the caller names it
    assert offline_shift_failures([], 2 * ROW_PX, PHONE_PX, max_growth=2 * ROW_PX) == []


# ---- the one-row decision from measured widths (lane NB1f) ----
#
# `one_row` is whether the chips of `#status-pills` fit one row by their MEASURED widths. The status chip says
# "speech engine not available" when the app has no engine (the e2e fixture app has none unless BOLDIARY_URL is
# set), about 300 px, so the three chips can need two rows at a width where the viewport rule of 853 px expects
# one. A caller that measured passes the result; `None` keeps the viewport rule.
SHARED_WIDTHS = [320, 390, 852, 853, 1280, 1440]
TWO_ROWS_PX = 34.0  # a chip row and its gap, the growth of a measured two-row strip in these cases


def test_one_row_is_an_optional_argument_and_none_is_its_default() -> None:
    assert inspect.signature(offline_shift_failures).parameters["one_row"].default is None


@pytest.mark.parametrize("width", SHARED_WIDTHS)
def test_a_measured_one_row_fails_a_strip_that_grew_by_a_row_at_any_width(width: int) -> None:
    failures = offline_shift_failures([], 40.0, width, one_row=True)
    assert len(failures) == 1, failures
    assert "#status-pills" in failures[0] and "G = 40.0" in failures[0]


@pytest.mark.parametrize("width", SHARED_WIDTHS)
def test_a_measured_one_row_gives_every_block_the_old_one_pixel_rule_at_any_width(
    width: int,
) -> None:
    assert (
        offline_shift_failures([("engine-status", 0.0, 1.0, True)], 1.0, width, one_row=True) == []
    )
    assert (
        offline_shift_failures([("engine-status", 0.0, 2.0, True)], 1.0, width, one_row=True) != []
    )
    assert (
        offline_shift_failures([("engine-status", 0.0, 34.0, True)], 1.0, width, one_row=True) != []
    )
    assert offline_shift_failures([], 0.0, width, one_row=True) == []


@pytest.mark.parametrize("width", SHARED_WIDTHS)
def test_a_measured_two_rows_let_the_blocks_below_follow_the_strip_at_any_width(width: int) -> None:
    moves = [
        ("engine-status", 0.0, TWO_ROWS_PX, True),
        ("honesty", 0.0, TWO_ROWS_PX + 1.0, True),
        ("saved-list", 0.0, 0.0, False),
    ]
    assert offline_shift_failures(moves, TWO_ROWS_PX, width, one_row=False) == []


@pytest.mark.parametrize("width", SHARED_WIDTHS)
def test_a_measured_two_rows_keep_the_cap_and_the_rule_for_what_is_before_the_strip(
    width: int,
) -> None:
    over = PILL_ROW_MAX_PX + 0.5
    assert len(offline_shift_failures([], over, width, one_row=False)) == 1
    assert offline_shift_failures([], float(PILL_ROW_MAX_PX), width, one_row=False) == []
    before = [("topbar", 0.0, TWO_ROWS_PX, False)]
    assert len(offline_shift_failures(before, TWO_ROWS_PX, width, one_row=False)) == 1
    below_by_two = [("engine-status", 0.0, TWO_ROWS_PX + 2.0, True)]
    assert len(offline_shift_failures(below_by_two, TWO_ROWS_PX, width, one_row=False)) == 1
    below_by_one = [("engine-status", 0.0, TWO_ROWS_PX + 1.0, True)]
    assert offline_shift_failures(below_by_one, TWO_ROWS_PX, width, one_row=False) == []


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize(
    ("growth", "dy"),
    [(0.0, 0.0), (1.0, 1.0), (34.0, 34.0), (34.0, 36.0), (44.0, 44.0), (50.0, 0.0)],
)
def test_none_keeps_the_viewport_rule_and_leaving_the_argument_out_is_none(
    width: int, growth: float, dy: float
) -> None:
    moves = [("engine-status", 0.0, dy, True), ("topbar", 0.0, 0.0, False)]
    omitted = offline_shift_failures(moves, growth, width)
    assert len(offline_shift_failures(moves, growth, width, one_row=None)) == len(omitted)
    by_viewport = offline_shift_failures(moves, growth, width, one_row=width >= ONE_ROW_FROM_PX)
    assert len(by_viewport) == len(omitted)


def test_none_expects_one_row_from_853_px_and_the_measure_overrides_it_both_ways() -> None:
    moves = [("engine-status", 0.0, TWO_ROWS_PX, True)]
    assert offline_shift_failures(moves, TWO_ROWS_PX, ONE_ROW_FROM_PX - 1, one_row=None) == []
    assert offline_shift_failures(moves, TWO_ROWS_PX, ONE_ROW_FROM_PX, one_row=None) != []
    # measured two rows at a width where the viewport rule expects one: no failure
    assert offline_shift_failures(moves, TWO_ROWS_PX, ONE_ROW_FROM_PX, one_row=False) == []
    assert offline_shift_failures(moves, TWO_ROWS_PX, 1280, one_row=False) == []
    # measured one row at a width where the viewport rule expects two: a grown strip fails
    assert offline_shift_failures(moves, TWO_ROWS_PX, ONE_ROW_FROM_PX - 1, one_row=True) != []
    assert offline_shift_failures(moves, TWO_ROWS_PX, 320, one_row=True) != []


def test_a_failure_says_whether_one_row_was_measured_or_expected_from_the_viewport() -> None:
    measured = offline_shift_failures([], 40.0, PHONE_PX, one_row=True)
    expected = offline_shift_failures([], 40.0, DEMO_PX)
    assert len(measured) == 1 and len(expected) == 1
    assert "measured" in measured[0] and "measured" not in expected[0]
    assert str(ONE_ROW_FROM_PX) in expected[0]
