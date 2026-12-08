"""The judge layer's style sheet (`app/static/judge.css`, lane R7) as data, for the tests that pin it.

`tests/helpers/page_markup.py` reads `styles.css` and splits a selector list at every comma. This sheet writes
`:is(a, b)` lists, so it needs a reader that splits only the commas that stand outside brackets.
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
JUDGE_CSS = STATIC / "judge.css"
STYLES_CSS = STATIC / "styles.css"

Rule = tuple[str | None, list[str], dict[str, str]]


def judge_text() -> str:
    return JUDGE_CSS.read_text(encoding="utf-8")


def strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def split_top_level(text: str, separator: str) -> list[str]:
    """`text` cut at `separator`, but only where no bracket or parenthesis is open."""
    parts: list[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == separator and depth == 0:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def declarations(body: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for declaration in split_top_level(body, ";"):
        name, _, value = declaration.partition(":")
        if value.strip():
            found[name.strip()] = " ".join(value.split())
    return found


def _blocks(text: str, media: str | None) -> list[Rule]:
    found: list[Rule] = []
    at = 0
    while (start := text.find("{", at)) >= 0:
        prelude = " ".join(text[at:start].split())
        depth, end = 1, start + 1
        while depth:
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        inner = text[start + 1 : end - 1]
        if prelude.startswith("@media"):
            found.extend(_blocks(inner, prelude))
        elif not prelude.startswith("@"):
            selectors = [" ".join(part.split()) for part in split_top_level(prelude, ",")]
            found.append((media, selectors, declarations(inner)))
        at = end
    return found


def judge_rules() -> list[Rule]:
    """Every rule of judge.css in file order: (the @media it stands in, its selectors, its declarations)."""
    return _blocks(strip_comments(judge_text()), None)


def judge_declared(selector: str, media: str | None = None) -> dict[str, str]:
    """The declarations of every rule whose selector list holds `selector`, merged, in the given @media."""
    merged: dict[str, str] = {}
    for block_media, selectors, body in judge_rules():
        if block_media == media and selector in selectors:
            merged.update(body)
    return merged


def root_tokens() -> set[str]:
    """Every custom property that `styles.css` declares in a `:root` block (colours, sizes, icons)."""
    css = strip_comments(STYLES_CSS.read_text(encoding="utf-8"))
    names: set[str] = set()
    for match in re.finditer(r"(?<![\w-]):root\s*\{", css):
        depth, end = 1, match.end()
        while depth:
            depth += (css[end] == "{") - (css[end] == "}")
            end += 1
        names.update(re.findall(r"(--[\w-]+)\s*:", css[match.end() : end]))
    return names
