"""The static page: grader markers, offline-only assets, no inline code, Hindi text and accessibility."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
INDEX = STATIC / "index.html"
HI_JSON = STATIC / "i18n" / "hi.json"
W3 = "http://www.w3.org/"
# The one narrow exception to "no external URL": the About sheet's send probe (see send-probe.js).
PROBE_URL = "https://offline-check.invalid/"
PROBE_HOST = "offline-check.invalid"
PROBE_FILE = "modules/send-probe.js"
VOID_TAGS = {"meta", "link", "input", "br", "hr", "img", "source", "area", "base", "col", "wbr"}

PAGE_IDS = (
    "mic-button stop-button sample-button sample-correct-button sample-confirm-button sample-pill "
    "mute-toggle typed-input typed-submit confirm-button correct-button cancel-draft correct-hint "
    "engine-status status household-list saved-list saved-empty transcript timer waveform "
    "danger-banner error-banner net-banner record-card readback-text readback-play toast"
).split()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _files(*patterns: str) -> list[Path]:
    found: list[Path] = []
    for pattern in patterns:
        found.extend(p for p in STATIC.rglob(pattern) if "fonts" not in p.relative_to(STATIC).parts)
    return sorted(set(found))


def _js_files() -> list[Path]:
    return sorted(STATIC.rglob("*.js"))


class _Elements(HTMLParser):
    """Collects every start tag and, per element, the text it owns."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.i18n_text: dict[str, list[str]] = {}
        self._stack: list[tuple[str, str | None, bool]] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag in VOID_TAGS:
            return
        gloss = tag == "small" and "gloss" in (a.get("class") or "").split()
        self._stack.append((tag, a.get("data-i18n"), gloss))
        key = a.get("data-i18n")
        if key is not None:
            self.i18n_text.setdefault(key, []).append("")

    def handle_endtag(self, tag):
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        if any(gloss for _, _, gloss in self._stack):
            return
        for _, key, _ in reversed(self._stack):
            if key is not None:
                self.i18n_text[key][-1] += data
                return


def _parse(html: str) -> _Elements:
    parser = _Elements()
    parser.feed(html)
    return parser


def test_grader_markers():
    html = _read(INDEX)
    assert "<title>BolDiary" in html
    assert 'data-boldiary="main"' in html
    assert 'id="mic-button"' in html
    assert 'lang="hi"' in html
    assert len(html.encode("utf-8")) > 2048
    assert not re.search(r'welcome to nginx|swagger|redoc|"detail"', html, re.IGNORECASE)


REF_ATTR = re.compile(r"""\b(?:src|href)\s*=\s*["']([^"']+)["']""")
CSS_URL = re.compile(r"""url\(\s*["']?([^"')]+)["']?\s*\)""")
STATIC_LITERAL = re.compile(r"""/static/[A-Za-z0-9_./-]*[A-Za-z0-9_]""")


def _resolve(reference: str, origin: Path) -> Path | None:
    if reference.startswith(("data:", "#")) or re.match(r"[a-z]+:", reference):
        return None
    clean = reference.split("#")[0].split("?")[0]
    if clean.startswith("/static/"):
        return STATIC / clean.removeprefix("/static/")
    if clean.startswith("/"):
        return None  # a server route, not a file: the contract test covers those
    return origin.parent / clean


def test_every_referenced_asset_exists():
    checked = 0
    for path in _files("*.html", "*.css", "*.svg", "*.js"):
        text = _read(path)
        references = set(STATIC_LITERAL.findall(text))
        if path.suffix == ".html":
            references |= set(REF_ATTR.findall(text))
        if path.suffix == ".css":
            references |= set(CSS_URL.findall(text))
        for reference in references:
            target = _resolve(reference, path)
            if target is None:
                continue
            checked += 1
            assert target.is_file(), f"{path.name} refers to missing {reference}"
    assert checked >= 6


def _foreign_urls(text: str) -> list[str]:
    """Every http(s) literal of `text` except the w3.org namespaces and the one allow-listed probe address."""
    found = re.findall(r"https?://[^\s\"'<>)]+", text)
    return [url for url in found if not url.startswith(W3) and url != PROBE_URL]


def test_no_external_urls():
    for path in _files("*.html", "*.css", "*.svg", "*.js", "i18n/*.json"):
        text = _read(path)
        foreign = _foreign_urls(text)
        assert not foreign, f"{path.name}: {foreign}"
        assert "@import" not in text, path.name


def test_the_probe_address_is_the_only_literal_the_url_test_lets_through():
    assert _foreign_urls(f'fetch("{PROBE_URL}", {{ mode: "no-cors" }});') == []
    assert _foreign_urls('xmlns="http://www.w3.org/2000/svg"') == []
    for other in (
        "https://example.com/",
        "https://offline-check.invalid.example/",
        "https://offline-check.invalid/x",
        "https://offline-check.invalid",
        "http://offline-check.invalid/",
        "https://sub.offline-check.invalid/",
    ):
        assert _foreign_urls(f'fetch("{other}")') == [other], other
    both = f'a("{PROBE_URL}"); b("https://example.com/");'
    assert _foreign_urls(both) == ["https://example.com/"]


def test_the_probe_address_occurs_once_and_only_in_the_send_probe_module():
    holders = {}
    for path in sorted(STATIC.rglob("*")):
        relative = path.relative_to(STATIC)
        if not path.is_file() or "fonts" in relative.parts:
            continue
        count = path.read_bytes().count(PROBE_HOST.encode())
        if count:
            holders[relative.as_posix()] = count
    assert holders == {PROBE_FILE: 1}, holders
    assert _read(STATIC / PROBE_FILE).count(PROBE_URL) == 1


def test_no_inline_script_style_or_handlers():
    html = _read(INDEX)
    assert "<style" not in html.lower()
    assert "style=" not in html
    assert not re.search(r"\son[a-z]+\s*=", html), "inline event handler"
    scripts = [a for t, a in _parse(html).tags if t == "script"]
    assert scripts and all(a.get("src") for a in scripts), "inline <script>"
    for path in _js_files():
        assert 'setAttribute("style"' not in _read(path), path.name


UNSAFE_SINKS = (
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
)


def test_no_unsafe_dom_sinks():
    for path in _js_files():
        text = _read(path)
        for sink in UNSAFE_SINKS:
            assert sink not in text, f"{path.name} uses {sink}"


def test_static_text_matches_hi_json():
    dictionary = json.loads(_read(HI_JSON))
    parsed = _parse(_read(INDEX))
    assert parsed.i18n_text, "no data-i18n element in the page"
    for key, texts in parsed.i18n_text.items():
        assert key in dictionary, f"{key} missing from hi.json"
        # one key may stand on two elements (the two step strips): each one must match
        for text in texts:
            assert " ".join(text.split()) == " ".join(dictionary[key].split()), key


T_CALL = re.compile(r"""\bt\(\s*["']([A-Za-z0-9_.]+)["']""")


def test_js_keys_exist_in_hi_json():
    dictionary = json.loads(_read(HI_JSON))
    sources = [STATIC / "app.js", *sorted((STATIC / "modules").glob("*.js"))]
    seen = 0
    for path in sources:
        for key in T_CALL.findall(_read(path)):
            seen += 1
            assert key in dictionary, f"{path.name} uses unknown key {key}"
    assert seen > 0


def test_required_testids_present():
    tags = _parse(_read(INDEX)).tags
    ids = {a["id"] for _, a in tags if a.get("id")}
    for _, attrs in tags:
        if attrs.get("data-testid"):
            assert attrs.get("id") == attrs["data-testid"], attrs
    assert not [name for name in PAGE_IDS if name not in ids]


class _GlossCount(HTMLParser):
    """Counts the non-empty English gloss lines inside each element of interest."""

    def __init__(self) -> None:
        super().__init__()
        self.found: dict[str, int] = {}
        self._stack: list[tuple[str, str | None]] = []
        self._gloss_text: list[str] | None = None
        self._counter = 0

    @staticmethod
    def _label(tag: str, attrs: dict[str, str | None]) -> str | None:
        if tag in ("button", "h1"):
            return tag
        return attrs.get("id") if attrs.get("id") in WRAPPED_BY_GLOSS else None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in VOID_TAGS:
            return
        label = self._label(tag, a)
        if label is not None:
            self._counter += 1
            label = f"{label}#{self._counter}:{a.get('id') or ''}"
            self.found[label] = 0
        self._stack.append((tag, label))
        if tag == "small" and a.get("class") == "gloss" and a.get("lang") == "en":
            self._gloss_text = []

    def handle_endtag(self, tag):
        if tag == "small" and self._gloss_text is not None:
            if "".join(self._gloss_text).strip():
                for _, label in self._stack:
                    if label is not None:
                        self.found[label] += 1
            self._gloss_text = None
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        if self._gloss_text is not None:
            self._gloss_text.append(data)


WRAPPED_BY_GLOSS = {"danger-banner", "engine-status", "household-list", "saved-list"}


def test_gloss_lines():
    counter = _GlossCount()
    counter.feed(_read(INDEX))
    assert len(counter.found) >= 8 + len(WRAPPED_BY_GLOSS)
    for label, count in counter.found.items():
        assert count == 1, f"{label} has {count} English gloss lines"
    named = {label.split(":", 1)[1] for label in counter.found}
    assert WRAPPED_BY_GLOSS <= named


def _luminance(hex_color: str) -> float:
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _root_tokens(css: str) -> dict[str, str]:
    block = re.search(r":root\s*\{([^}]*)\}", css)
    assert block, ":root block missing"
    return {k: v.strip().upper() for k, v in re.findall(r"(--[a-z-]+)\s*:\s*([^;]+);", block[1])}


def test_css_tokens_contrast_and_reduced_motion():
    css = _read(STATIC / "styles.css")
    tokens = _root_tokens(css)
    expected = {
        "--fg": "#1B1B1B",
        "--muted": "#595959",
        "--danger": "#B00020",
        "--bg": "#FFFFFF",
        "--ok": "#1B5E20",
        "--amber-fg": "#5C3D00",
        "--amber-bg": "#FFF3CD",
        "--amber-border": "#B26A00",
        "--focus": "#0B57D0",
    }
    for name, value in expected.items():
        assert tokens.get(name) == value, name
    bg = tokens["--bg"]
    for name in ("--fg", "--muted", "--danger", "--ok"):
        assert _contrast(tokens[name], bg) >= 4.5, name
    assert _contrast(tokens["--amber-fg"], tokens["--amber-bg"]) >= 4.5
    assert _contrast(tokens["--amber-border"], bg) >= 3
    assert _contrast(tokens["--amber-border"], tokens["--amber-bg"]) >= 3
    assert _contrast(tokens["--focus"], bg) >= 3
    assert "@media (prefers-reduced-motion: reduce)" in css


def test_fonts_cover_devanagari():
    from fontTools.ttLib import TTFont

    fonts = STATIC / "fonts"
    names = ("NotoSansDevanagari-Regular.woff2", "NotoSansDevanagari-Bold.woff2")
    for name in names:
        path = fonts / name
        assert path.stat().st_size < 150000, name
        cmap = TTFont(path).getBestCmap()
        assert 0x0915 in cmap and 0x094D in cmap, name
    assert (fonts / "OFL.txt").is_file()
