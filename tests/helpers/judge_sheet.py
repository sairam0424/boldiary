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


def _body(text: str) -> tuple[str, list[tuple[str, str]]]:
    """A block's inner text cut into its own declarations and its nested blocks (prelude, inner)."""
    own: list[str] = []
    nested: list[tuple[str, str]] = []
    at = 0
    while at < len(text):
        semicolon = split_top_level(text[at:], ";")[0]
        brace = text.find("{", at)
        if brace >= 0 and brace < at + len(semicolon):
            depth, end = 1, brace + 1
            while depth:
                depth += (text[end] == "{") - (text[end] == "}")
                end += 1
            nested.append((" ".join(text[at:brace].split()), text[brace + 1 : end - 1]))
            at = end
        else:
            own.append(semicolon)
            at += len(semicolon) + 1
    return ";".join(own), nested


def _flatten(parent: list[str], nested_selectors: str) -> list[str]:
    """A nested selector list read as the browser does: the parent's list stands in `:is()` before it."""
    group = f":is({', '.join(parent)})" if len(parent) > 1 or " " in parent[0] else parent[0]
    return [f"{group} {' '.join(n.split())}" for n in split_top_level(nested_selectors, ",")]


def _blocks(text: str, media: str | None, parent: list[str] | None = None) -> list[Rule]:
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
            if parent is None:
                selectors = [" ".join(part.split()) for part in split_top_level(prelude, ",")]
            else:
                selectors = _flatten(parent, prelude)
            own, nested = _body(inner)
            found.append((media, selectors, declarations(own)))
            for sub_prelude, sub_inner in nested:
                found.extend(_blocks(f"{sub_prelude} {{{sub_inner}}}", media, selectors))
        at = end
    return found


def rules_in(css: str) -> list[Rule]:
    """Every rule of a style sheet text in file order: (the @media it stands in, its selectors, its declarations)."""
    return _blocks(strip_comments(css), None)


def judge_rules() -> list[Rule]:
    """Every rule of judge.css in file order: (the @media it stands in, its selectors, its declarations)."""
    return rules_in(judge_text())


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


# ---- a small selector engine, for the one question a browser would answer: which rules reach which element ----
#
# It reads the grammar that judge.css uses (type, #id, .class, [attr=value], :is, :not, :has, :first-child,
# :nth-child(an+b), and the descendant combinator) and refuses anything else, so a selector it cannot read
# fails a test instead of being skipped. `:has()` is answered from one flag of the model, because the only
# thing the layer asks of it is whether the BP panel is open.

BP_PANEL_OPEN = "#numeric-fix:not([hidden])"


class Node:
    """One element of the model: its tag, id, classes, attributes, place among its siblings and parent."""

    def __init__(
        self,
        tag: str,
        parent: Node | None = None,
        *,
        id: str = "",
        classes: tuple[str, ...] = (),
        attrs: dict[str, str] | None = None,
        nth: int = 1,
        bp_open: bool = False,
    ) -> None:
        self.tag, self.parent, self.id, self.classes = tag, parent, id, classes
        self.attrs, self.nth, self.bp_open = attrs or {}, nth, bp_open


def _compounds(selector: str) -> list[str]:
    parts = [part for part in split_top_level(selector.strip(), " ") if part]
    assert not any(part in ">+~" for part in parts), f"only descendant combinators: {selector}"
    return parts


def _simple(compound: str) -> list[str]:
    """A compound selector cut into its simple selectors: `body:is(a, b)[x]` -> body, :is(a, b), [x]."""
    found: list[str] = []
    start = 0
    depth = 0
    for index, char in enumerate(compound):
        if depth == 0 and index > start and char in "#.:[":
            found.append(compound[start:index])
            start = index
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
    found.append(compound[start:])
    return [part for part in found if part]


def _nth(formula: str, position: int) -> bool:
    text = formula.replace(" ", "")
    if re.fullmatch(r"\d+", text):
        return position == int(text)
    found = re.fullmatch(r"([+-]?\d*)n([+-]\d+)?", text)
    assert found, f"cannot read :nth-child({formula})"
    step = {"": 1, "+": 1, "-": -1}.get(found[1], None)
    step = int(found[1]) if step is None else step
    shift = int(found[2] or 0)
    return any(step * n + shift == position for n in range(0, 20))


def _match_simple(simple: str, node: Node) -> bool:
    if simple.startswith("#"):
        return node.id == simple[1:]
    if simple.startswith("."):
        return simple[1:] in node.classes
    if simple.startswith("["):
        name, _, value = simple[1:-1].partition("=")
        return node.attrs.get(name) == value.strip("\"'") if value else name in node.attrs
    if simple.startswith(":"):
        name, _, args = simple[1:].partition("(")
        args = args.removesuffix(")")
        if name == "first-child":
            return node.nth == 1
        if name == "nth-child":
            return _nth(args, node.nth)
        if name == "is":
            return any(matches(alt, node) for alt in split_top_level(args, ","))
        if name == "not":
            return not any(matches(alt, node) for alt in split_top_level(args, ","))
        if name == "has":
            assert args.strip() == BP_PANEL_OPEN, f"the model answers only :has({BP_PANEL_OPEN})"
            return node.bp_open
        raise AssertionError(f"selector engine: cannot read :{name}")
    return simple == node.tag


def _match_compound(compound: str, node: Node) -> bool:
    return all(_match_simple(simple, node) for simple in _simple(compound))


def matches(selector: str, node: Node) -> bool:
    """Whether the (descendant-combinator) selector reaches `node`, ancestors read from `node.parent`."""
    parts = _compounds(selector)

    def climb(upto: int, at: Node | None) -> bool:
        if upto < 0:
            return True
        while at is not None:
            if _match_compound(parts[upto], at) and climb(upto - 1, at.parent):
                return True
            at = at.parent
        return False

    return _match_compound(parts[-1], node) and climb(len(parts) - 2, node.parent)


def css_length(value: str, tokens: dict[str, str]) -> float:
    """A length of the sheets in px: `48px`, a token `var(--target)`, or a sum `calc(56px + var(--target) + var(--s1))`."""
    text = re.sub(r"var\((--[\w-]+)\)", lambda found: tokens[found.group(1)], value.strip())
    inside = re.fullmatch(r"calc\((.*)\)", text)
    total = 0.0
    for term in (inside.group(1) if inside else text).split(" + "):
        assert term.strip().endswith("px"), f"not a px length: {value!r}"
        total += float(term.strip()[:-2])
    return total
