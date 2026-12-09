"""The rule the browser tests of the offline notice share for what may move when the offline pill appears.

`#offline-ok` is drawn only while the line is offline. It is a new box in the wrapping flex row
`#status-pills`, so at a narrow width it wraps onto a row of its own and the blocks after that strip (the engine
report, the note) move down by that row. The browser tests that compare positions before and after going offline
(`test_ui_idle_fit.py`, `test_ui_phone_header.py`, `test_ui_notice_clear.py`) judge the move with
`offline_shift_failures`. These cases pin the rule itself, with no browser, so a rule that stopped catching a
shift would be seen here:

- every element before the pill, or inside `#status-pills`: at most 1 px either way;
- every element after `#status-pills`: at most 1 px sideways, and down by at least 0 and at most G + 1 px, where
  G is how far the bottom edge of `#status-pills` moved;
- from 853 px wide the three chips share one row: G is at most 1 px and the old rule (1 px, every element, both
  ways) applies unchanged;
- a failure names the element and G.
"""

from __future__ import annotations

import pytest

from tests.helpers.ui_geometry import ONE_ROW_FROM_PX, SHIFT_MAX_PX, offline_shift_failures

ROW_PX = 44.0  # a chip row and the gap above it: what the pill's own row adds at a phone width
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
