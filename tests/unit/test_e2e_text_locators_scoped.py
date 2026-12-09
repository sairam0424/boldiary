"""A text locator in an e2e file must not be built straight on `page` when the About trigger or sheet repeats it.

The About trigger (`#about-open`, in the header) and the About sheet (`#about-sheet`, after `</main>`) say again
what the page already says: the words of the demo chip, the privacy note, the prototype note, the close button of
the BP panel and the English gloss of each. Playwright's `get_by_text`, `text=`, `:text(` and
`get_by_role(name=...)` match hidden elements too and are strict, so a locator built straight on `page` either
resolves FIRST to the trigger's hidden label (`page.get_by_text("प्रोटोटाइप").first` is the header button, not the
footer note) or raises a strict-mode violation (two matches). The fix is to scope such a locator to its real
container, for example `page.locator("#status-zone, #honesty").get_by_text(...)`.

The list of repeated strings is not typed in here: it is derived from `index.html` and `hi.json` (the text of every
element inside `#about-open` and `#about-sheet` against the text of everything else). A locator string is flagged
when it is part of a text inside the trigger or sheet AND part of a text outside them. Strings that occur only
inside (the probe button, the result lines) are not repeats: a locator for them finds the sheet and nothing else.

What it reads: every `tests/e2e/*.py`, as a syntax tree, so nothing is run and no browser starts. A string that
cannot be worked out from the source (built at run time) is not judged; module-level constants, the loop
variable of `for x in CONSTANT:` and `HI["key"]` lookups are followed.
"""

from __future__ import annotations

import ast
import json
import re
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.helpers.page_markup import STATIC, VOID_TAGS, index_html

ROOT = Path(__file__).resolve().parents[2]
E2E_DIR = ROOT / "tests" / "e2e"
INSIDE_IDS = ("about-open", "about-sheet")
ABOUT_KEY_PREFIX = "about."
TEXT_METHODS = {
    "get_by_text",
    "get_by_label",
    "get_by_title",
    "get_by_alt_text",
    "get_by_placeholder",
}
CSS_TEXT_ENGINE = re.compile(r"^\s*text\s*=\s*(.+)$")
CSS_TEXT_PSEUDO = re.compile(r":(?:has-)?text\((.*?)\)")

# Tests that are about the sheet itself may name its words at page level. The one file today scopes every locator
# to an id already, so it needs no entry; the entry is the documented place for a dialog test that has to.
ABOUT_DIALOG_TESTS = {
    "tests/e2e/test_ui_judge_about.py": "drives the trigger and the sheet; its locators are ids inside them",
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class _Texts(HTMLParser):
    """The text of index.html: whole text of each element inside the trigger or sheet, and the nodes outside."""

    def __init__(self) -> None:
        super().__init__()
        self._open: list[tuple[str, bool, list[str]]] = []
        self.inside_elements: list[str] = []
        self.outside_nodes: list[str] = []
        self.inside_keys: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        inside = (bool(self._open) and self._open[-1][1]) or found.get("id") in INSIDE_IDS
        if inside and found.get("data-i18n"):
            self.inside_keys.add(found["data-i18n"] or "")
        if tag not in VOID_TAGS:
            self._open.append((tag, inside, []))

    def handle_data(self, data: str) -> None:
        text = _norm(data)
        if not text or not self._open:
            return
        for _, _, parts in self._open:
            parts.append(text)
        if not self._open[-1][1]:
            self.outside_nodes.append(text)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index][0] == tag:
                for _, inside, parts in reversed(self._open[index:]):
                    if inside:
                        self.inside_elements.append(" ".join(parts))
                del self._open[index:]
                return


def _hi() -> dict[str, str]:
    return json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))


@cache
def _universe() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(texts inside the trigger and sheet, texts outside them), the strings of hi.json counted on the right side."""
    page = _Texts()
    page.feed(index_html())
    hi = _hi()
    about_keys = {key for key in hi if key.startswith(ABOUT_KEY_PREFIX)} | page.inside_keys
    inside = list(page.inside_elements)
    for key in about_keys:
        inside += [hi[name] for name in (key, f"{key}_gloss") if name in hi]
    outside = list(page.outside_nodes) + [
        v for k, v in hi.items() if not k.startswith(ABOUT_KEY_PREFIX)
    ]
    return tuple(_norm(t) for t in inside), tuple(_norm(t) for t in outside)


def is_repeated(text: str, *, exact: bool = False) -> bool:
    """True when the trigger or sheet and something else on the page both carry this text (or a part of it)."""
    inside, outside = _universe()
    wanted = _norm(text)
    if not wanted:
        return False
    if exact:
        return wanted in inside and wanted in outside
    low = wanted.casefold()
    return any(low in t.casefold() for t in inside) and any(low in t.casefold() for t in outside)


# ---------------------------------------------------------------------------------------------- the e2e side


def _is_page(node: ast.expr) -> bool:
    return (isinstance(node, ast.Name) and node.id == "page") or (
        isinstance(node, ast.Attribute) and node.attr == "page"
    )


def _literals(expr: ast.AST, names: dict[str, list[str]], hi: dict[str, str]) -> list[str]:
    out: list[str] = []
    for node in ast.walk(expr):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append(node.value)
        elif isinstance(node, ast.Name) and node.id in names:
            out.extend(names[node.id])
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "HI"
        ):
            key = node.slice
            if isinstance(key, ast.Constant) and key.value in hi:
                out.append(hi[key.value])
    return out


def _names(tree: ast.Module, hi: dict[str, str]) -> dict[str, list[str]]:
    """Module-level constants, and the loop variable of `for x in CONSTANT:` bound to that constant's strings."""
    names: dict[str, list[str]] = {}
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            found = _literals(stmt.value, {}, hi)
            if found:
                names[stmt.targets[0].id] = found
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            found = _literals(node.iter, names, hi)
            if found:
                names[node.target.id] = found
    return names


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _is_exact(call: ast.Call) -> bool:
    flag = _keyword(call, "exact")
    return isinstance(flag, ast.Constant) and flag.value is True


def _wanted(call: ast.Call, method: str) -> list[ast.expr]:
    """The expressions of a page-level call that are searched for as text (none when the call is not a text locator)."""
    first = call.args[0] if call.args else None
    if method in TEXT_METHODS:
        return [first] if first is not None else []
    if method == "get_by_role":
        name = _keyword(call, "name")
        return [name] if name is not None else []
    if (
        method != "locator"
        or not isinstance(first, ast.Constant)
        or not isinstance(first.value, str)
    ):
        return []
    selector = first.value
    engine = CSS_TEXT_ENGINE.match(selector)
    if engine:
        return [ast.Constant(engine.group(1).strip("\"'/"))]
    pseudo = CSS_TEXT_PSEUDO.search(selector)
    scoped = "#" in selector or "data-testid" in selector
    if pseudo and "#" not in selector[: pseudo.start()]:
        return [ast.Constant(pseudo.group(1).strip("\"'"))]
    has_text = _keyword(call, "has_text")
    return [has_text] if has_text is not None and not scoped else []


def violations_in_source(source: str) -> list[str]:
    """`line: call(text)` for every page-level text locator of this source that uses a repeated string."""
    tree = ast.parse(source)
    hi = _hi()
    names = _names(tree, hi)
    found: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if not _is_page(node.func.value):
            continue
        exact = _is_exact(node)
        for expr in _wanted(node, node.func.attr):
            for text in _literals(expr, names, hi):
                if is_repeated(text, exact=exact):
                    found.append(f"line {node.lineno}: page.{node.func.attr}(... {text!r})")
    return sorted(set(found))


def e2e_files() -> list[Path]:
    return sorted(E2E_DIR.glob("*.py"))


def _relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


# ------------------------------------------------------------------------------------------------- the pins


def test_no_e2e_text_locator_built_on_page_uses_a_string_the_trigger_or_sheet_repeats() -> None:
    files = [p for p in e2e_files() if _relative(p) not in ABOUT_DIALOG_TESTS]
    assert files, "no e2e files found"
    found = {
        _relative(path): hits
        for path in files
        if (hits := violations_in_source(path.read_text(encoding="utf-8")))
    }
    assert not found, (
        "scope these locators to their container (for the footer words "
        "page.locator('#status-zone, #honesty').get_by_text(...), for the BP panel "
        "page.locator('#numeric-fix').get_by_...) because the About trigger or sheet repeats the text: "
        f"{found}"
    )


def test_the_dialog_allow_list_names_files_that_exist_and_are_about_the_sheet() -> None:
    for relative, reason in ABOUT_DIALOG_TESTS.items():
        path = ROOT / relative
        assert path.is_file(), f"{relative} is on the allow-list but is not there"
        assert reason.strip(), f"{relative} is on the allow-list without a reason"
        assert "#about-sheet" in path.read_text(encoding="utf-8"), (
            f"{relative} is not about the sheet"
        )


def test_the_dialog_test_that_is_allow_listed_needs_no_exception_today() -> None:
    source = (ROOT / "tests/e2e/test_ui_judge_about.py").read_text(encoding="utf-8")
    assert violations_in_source(source) == [], "scope the locators of the dialog test too"


@pytest.mark.parametrize(
    "text",
    [
        "प्रोटोटाइप",
        "चिकित्सक",
        "डेमो डेटा",
        "माइक की आवाज़",
        "बंद कीजिए",
        "Close",
    ],
)
def test_the_strings_the_sheet_and_trigger_repeat_are_derived_from_the_page(text: str) -> None:
    assert is_repeated(text), (
        f"{text!r} is on the trigger or sheet and elsewhere, but was not derived"
    )


@pytest.mark.parametrize(
    "text",
    ["बाहर भेजकर देखिए", "इंटरनेट के बिना चल रहा है", "आवाज़ बंद कीजिए", "नमूना आवाज़ चलाइए", "लक्ष्मी"],
)
def test_strings_that_live_in_one_place_only_are_not_flagged(text: str) -> None:
    assert not is_repeated(text), f"{text!r} is in one place only on the page"


def test_exact_matching_flags_only_a_whole_text_that_is_repeated() -> None:
    assert is_repeated("बंद कीजिए", exact=True)
    assert not is_repeated("बंद", exact=True)


@pytest.mark.parametrize(
    "line",
    [
        'page.get_by_text("प्रोटोटाइप").first',
        'ui.page.get_by_text("चिकित्सक")',
        'page.locator("text=बंद कीजिए")',
        "page.locator(\"button:has-text('डेमो डेटा')\")",
        'page.locator("button", has_text="बंद कीजिए")',
        'page.get_by_role("button", name=re.compile(HI["numfix.close"]))',
        'page.get_by_text(HI["demo.chip"])',
        "WORDS = ('प्रोटोटाइप',)\nfor w in WORDS:\n    page.get_by_text(w)",
    ],
)
def test_the_detector_flags_a_locator_built_straight_on_the_page(line: str) -> None:
    assert violations_in_source(line), f"not flagged: {line}"


@pytest.mark.parametrize(
    "line",
    [
        'page.locator("#status-zone, #honesty").get_by_text("प्रोटोटाइप").first',
        'page.locator("#numeric-fix").get_by_role("button", name="बंद कीजिए")',
        'page.locator("#household-list li", has_text="बंद कीजिए")',
        "page.locator(\"#status-zone :text('डेमो डेटा')\")",
        'dialog.get_by_text("बंद कीजिए")',
        'page.get_by_role("button")',
        'page.get_by_text("लक्ष्मी")',
        'page.get_by_text(HI["status.offline_ok"], exact=True)',
    ],
)
def test_the_detector_leaves_a_scoped_or_unrepeated_locator_alone(line: str) -> None:
    assert violations_in_source(line) == [], f"flagged: {line}"
