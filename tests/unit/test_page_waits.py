"""`wait_until` polls with `page.evaluate` (CSP-safe) and never with `page.wait_for_function`.

A fake page and a fake clock stand in for Playwright: no browser starts and no real time passes.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.helpers import page_waits
from tests.helpers.page_waits import wait_until

EXPRESSION = "document.getElementById('about-sheet').open"
FUNCTION_EXPRESSION = "() => !document.getElementById('sample-button').disabled"


class CspBlindCall(RuntimeError):
    """`wait_for_function` polls with eval inside the page, which the strict policy of the app refuses."""


class FakeClock:
    """Whole milliseconds, so that the deadline and the clock compare as equal floats."""

    def __init__(self) -> None:
        self.milliseconds = 0

    def __call__(self) -> float:
        return self.milliseconds / 1000


class FakePage:
    """`evaluate` answers from a script (the last answer repeats); sleeping moves the fake clock."""

    def __init__(self, clock: FakeClock, answers: list[Any]) -> None:
        self.clock = clock
        self.answers = answers
        self.evaluated: list[str] = []
        self.slept: list[float] = []
        self.calls: list[str] = []

    def evaluate(self, expression: str) -> Any:
        self.calls.append("evaluate")
        self.evaluated.append(expression)
        index = min(len(self.evaluated), len(self.answers)) - 1
        return self.answers[index]

    def wait_for_timeout(self, timeout: float) -> None:
        self.calls.append("wait_for_timeout")
        self.slept.append(timeout)
        self.clock.milliseconds += int(timeout)

    def wait_for_function(self, *args: Any, **kwargs: Any) -> None:
        self.calls.append("wait_for_function")
        raise CspBlindCall(f"wait_for_function{args}")


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock()
    monkeypatch.setattr(page_waits, "monotonic", fake)
    return fake


@pytest.mark.parametrize("expression", [EXPRESSION, FUNCTION_EXPRESSION])
def test_a_predicate_that_is_true_at_the_first_check_returns_without_sleeping(
    clock: FakeClock, expression: str
) -> None:
    page = FakePage(clock, [True])
    assert wait_until(page, expression) is None
    assert page.evaluated == [expression], "the expression goes to page.evaluate unchanged"
    assert page.slept == []


def test_it_returns_when_the_predicate_turns_true_after_some_polls(clock: FakeClock) -> None:
    page = FakePage(clock, [False, False, False, True])
    wait_until(page, EXPRESSION)
    assert page.evaluated == [EXPRESSION] * 4
    assert page.slept == [50, 50, 50], "it sleeps the default interval between the checks"


def test_the_interval_is_the_one_asked_for(clock: FakeClock) -> None:
    page = FakePage(clock, [False, True])
    wait_until(page, EXPRESSION, interval_ms=20)
    assert page.slept == [20]


@pytest.mark.parametrize("value", [False, 0, "", None])
def test_a_falsy_answer_keeps_it_polling(clock: FakeClock, value: object) -> None:
    page = FakePage(clock, [value, True])
    wait_until(page, EXPRESSION)
    assert len(page.evaluated) == 2


@pytest.mark.parametrize("value", [True, 1, "about-open", [0]])
def test_a_truthy_answer_ends_it(clock: FakeClock, value: object) -> None:
    page = FakePage(clock, [value])
    wait_until(page, EXPRESSION)
    assert len(page.evaluated) == 1


def test_it_raises_an_assertion_error_naming_the_expression_on_timeout(clock: FakeClock) -> None:
    page = FakePage(clock, [False])
    with pytest.raises(AssertionError) as raised:
        wait_until(page, EXPRESSION, timeout_ms=200, interval_ms=50)
    assert str(raised.value) == f"timed out after 200 ms waiting for: {EXPRESSION}"
    assert len(page.evaluated) == 5, "checks at 0, 50, 100, 150 and 200 ms, then it gives up"
    assert page.slept == [50, 50, 50, 50]


def test_the_message_is_added_to_the_timeout_text(clock: FakeClock) -> None:
    page = FakePage(clock, [False])
    with pytest.raises(AssertionError, match=r"waiting for: .*\(the sheet never opened\)$"):
        wait_until(page, EXPRESSION, timeout_ms=100, message="the sheet never opened")


def test_a_zero_timeout_still_checks_once(clock: FakeClock) -> None:
    ready = FakePage(clock, [True])
    wait_until(ready, EXPRESSION, timeout_ms=0)
    assert len(ready.evaluated) == 1
    late = FakePage(clock, [False])
    with pytest.raises(AssertionError, match="timed out after 0 ms"):
        wait_until(late, EXPRESSION, timeout_ms=0)
    assert len(late.evaluated) == 1 and late.slept == []


def test_it_never_calls_wait_for_function(clock: FakeClock) -> None:
    """wait_for_function polls with eval inside the page: the strict policy blocks it when the first check is false."""
    page = FakePage(clock, [False, False, True])
    wait_until(page, EXPRESSION)
    timed_out = FakePage(clock, [False])
    with pytest.raises(AssertionError):
        wait_until(timed_out, EXPRESSION, timeout_ms=100)
    assert "wait_for_function" not in page.calls + timed_out.calls
    assert set(page.calls) == {"evaluate", "wait_for_timeout"}


def test_the_defaults_are_five_seconds_and_fifty_milliseconds() -> None:
    assert page_waits.DEFAULT_TIMEOUT_MS == 5000
    assert page_waits.DEFAULT_INTERVAL_MS == 50
