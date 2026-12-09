"""Waits for e2e tests that the page's strict Content-Security-Policy cannot break.

`page.wait_for_function(<string>)` is checked once through the DevTools protocol, which the page's policy does not
see, so it works when the predicate is already true. When it is false at that first check, Playwright polls by
evaluating the string INSIDE the page, and `script-src 'self'` (no `unsafe-eval`) refuses that with an
`EvalError`. `page.evaluate(<string>)` always goes through the protocol, so `wait_until` polls with it from the
test process, sleeping with `page.wait_for_timeout` between the checks.
"""

from __future__ import annotations

from time import monotonic
from typing import Any, Protocol

DEFAULT_TIMEOUT_MS = 5000
DEFAULT_INTERVAL_MS = 50


class _Page(Protocol):
    """The two methods of Playwright's `Page` that the wait uses."""

    def evaluate(self, expression: str, /) -> Any: ...

    def wait_for_timeout(self, timeout: float, /) -> None: ...


def wait_until(
    page: _Page,
    expression: str,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    interval_ms: int = DEFAULT_INTERVAL_MS,
    message: str = "",
) -> None:
    """Return once `page.evaluate(expression)` is truthy; raise AssertionError after `timeout_ms` otherwise.

    The expression is checked at once (no sleep when it is already true) and then every `interval_ms`.
    """
    deadline = monotonic() + timeout_ms / 1000
    while not page.evaluate(expression):
        if monotonic() >= deadline:
            detail = f" ({message})" if message else ""
            raise AssertionError(
                f"timed out after {timeout_ms} ms waiting for: {expression}{detail}"
            )
        page.wait_for_timeout(interval_ms)
