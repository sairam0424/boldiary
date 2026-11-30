"""The page's markup and its style sheet as data, for the tests that pin the layout.

`Page` is index.html as a tree of elements (document order kept); `style_rules()` is styles.css as
(the @media a rule sits in, its selectors, its declarations). Both read the files as they are on disk.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
VOID_TAGS = {"meta", "link", "input", "br", "hr", "img", "source", "area", "base", "col", "wbr"}

StyleRule = tuple[str | None, list[str], dict[str, str]]


@dataclass(eq=False)
class Element:
    tag: str
    attrs: dict[str, str | None]
    parent: Element | None
    children: list[Element] = field(default_factory=list)

    def walk(self) -> list[Element]:
        return [self, *(d for c in self.children for d in c.walk())]

    def ancestors(self) -> list[Element]:
        return [] if self.parent is None else [self.parent, *self.parent.ancestors()]


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.elements: list[Element] = []
        self._open: list[Element] = []

    def handle_starttag(self, tag, attrs):
        parent = self._open[-1] if self._open else None
        element = Element(tag, dict(attrs), parent)
        if parent is not None:
            parent.children.append(element)
        self.elements.append(element)
        if tag not in VOID_TAGS:
            self._open.append(element)

    def handle_endtag(self, tag):
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index].tag == tag:
                del self._open[index:]
                return

    def by_id(self, element_id: str) -> Element:
        found = [e for e in self.elements if e.attrs.get("id") == element_id]
        assert len(found) == 1, f"#{element_id} is on the page {len(found)} times"
        return found[0]

    def position(self, element_id: str) -> int:
        """Where the element starts in document order, to compare the order of two of them."""
        return self.elements.index(self.by_id(element_id))


def index_html() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


def parse_page() -> Page:
    page = Page()
    page.feed(index_html())
    return page


def _declarations(body: str) -> dict[str, str]:
    found = {}
    for declaration in body.split(";"):
        name, _, value = declaration.partition(":")
        if value.strip():
            found[name.strip()] = value.strip()
    return found


def _blocks(text: str, media: str | None = None) -> list[StyleRule]:
    found: list[StyleRule] = []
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
            found.append(
                (
                    media,
                    [" ".join(part.split()) for part in prelude.split(",")],
                    _declarations(inner),
                )
            )
        at = end
    return found


def style_rules() -> list[StyleRule]:
    css = (STATIC / "styles.css").read_text(encoding="utf-8")
    return _blocks(re.sub(r"/\*.*?\*/", "", css, flags=re.S))


def declared(selector: str, media: str | None = None) -> dict[str, str]:
    """The declarations of every rule whose selector list holds `selector`, in the given @media (or none)."""
    merged: dict[str, str] = {}
    for block_media, selectors, body in style_rules():
        if block_media == media and selector in selectors:
            merged.update(body)
    return merged
