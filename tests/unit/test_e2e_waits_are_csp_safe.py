"""The About and picker e2e files wait with `wait_until`, never with `page.wait_for_function`.

The app serves a strict Content-Security-Policy (`script-src 'self'`, no `unsafe-eval`). `wait_for_function(<string>)`
is evaluated through the DevTools protocol at the first check, so it works when the predicate is already true; when
it is false then, Playwright polls by evaluating the string inside the page and the policy refuses it with an
`EvalError`. These two files wait for a sheet to open or close, a result line to fill and the focus to move, all
false at the first check, so they use `tests/helpers/page_waits.py::wait_until` (`page.evaluate` in a loop).

What it reads: the two files as syntax trees, so nothing is run and no browser starts. A mention in a comment or a
docstring is not a call and is not flagged.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
E2E_DIR = ROOT / "tests" / "e2e"
CSP_SAFE_FILES = ("test_ui_judge_about.py", "test_ui_judge_picker.py")
IMPORT_LINE = "from tests.helpers.page_waits import wait_until"
REASON = (
    "page.wait_for_function(<string>) works only when the predicate is already true at the first check; "
    "when it is false first, Playwright polls with eval inside the page and the page's strict CSP "
    "(script-src 'self', no unsafe-eval) blocks it with an EvalError. "
    "Use tests.helpers.page_waits.wait_until(page, expression, timeout_ms=...) instead"
)


def calls_of(source: str, name: str) -> list[int]:
    """The line of every call to `x.name(...)` (as a method) or `name(...)` (as a function)."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (isinstance(func, ast.Attribute) and func.attr == name) or (
            isinstance(func, ast.Name) and func.id == name
        ):
            lines.append(node.lineno)
    return sorted(lines)


@pytest.mark.parametrize("name", CSP_SAFE_FILES)
def test_the_file_has_no_wait_for_function_call(name: str) -> None:
    path = E2E_DIR / name
    assert path.is_file(), f"{name} is gone: update CSP_SAFE_FILES"
    lines = calls_of(path.read_text(encoding="utf-8"), "wait_for_function")
    assert not lines, f"{name} calls .wait_for_function( at lines {lines}. {REASON}"


@pytest.mark.parametrize("name", CSP_SAFE_FILES)
def test_the_file_imports_and_uses_the_helper(name: str) -> None:
    source = (E2E_DIR / name).read_text(encoding="utf-8")
    assert IMPORT_LINE in source, f"{name} does not import wait_until. {REASON}"
    assert calls_of(source, "wait_until"), f"{name} never calls wait_until. {REASON}"


@pytest.mark.parametrize(
    "line",
    [
        "page.wait_for_function(\"document.body.dataset.state === 'idle'\")",
        "page.wait_for_function(OPEN_JS, timeout=ENGINE_WAIT_MS)",
        "ui.page.wait_for_function(f'!({OPEN_JS})')",
        "page.wait_for_function  (OPEN_JS)",
    ],
)
def test_the_detector_flags_a_wait_for_function_call(line: str) -> None:
    assert calls_of(line, "wait_for_function"), f"not flagged: {line!r}"


@pytest.mark.parametrize(
    "line",
    [
        "wait_until(page, OPEN_JS)",
        "# page.wait_for_function(OPEN_JS) was replaced",
        "NOTE = 'wait_for_function polls with eval'",
        "page.wait_for_timeout(700)",
    ],
)
def test_the_detector_leaves_the_helper_and_mentions_alone(line: str) -> None:
    assert not calls_of(line, "wait_for_function"), f"flagged: {line!r}"


ALL_E2E_FILES = sorted(path.name for path in E2E_DIR.glob("*.py"))


@pytest.mark.parametrize("name", ALL_E2E_FILES)
def test_no_e2e_file_calls_wait_for_function(name: str) -> None:
    """The boot waits (`state !== 'booting'`) are false at the first check when the page is still starting."""
    lines = calls_of((E2E_DIR / name).read_text(encoding="utf-8"), "wait_for_function")
    assert not lines, f"{name} calls .wait_for_function( at lines {lines}. {REASON}"


def test_the_scan_covers_the_e2e_files() -> None:
    assert len(ALL_E2E_FILES) >= 20 and "test_ui_judge_pill.py" in ALL_E2E_FILES
