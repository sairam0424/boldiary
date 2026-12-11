"""Dark mode, read from the style sheet as data (lane R6).

Light is the default for everyone. Dark is one block, `html[data-theme="dark"]`, that overrides only the
colour tokens of `:root` and sets `color-scheme: dark`; no component rule is repeated for it. The worker turns
it on with a button; the page never asks the system which scheme it prefers.

This file holds the numbers: every named pair of colours is measured in BOTH themes (WCAG relative luminance,
the ratios are printed when one fails), every dark colour keeps the hue family of its light twin, no colour
literal stands outside the two token blocks, and the light block is the one that was there before. The
browser checks are tests/e2e/test_ui_theme.py (written in lane R6, run later with the sound off).
"""

from __future__ import annotations

import colorsys
import re
import subprocess
from pathlib import Path

import pytest

from tests.helpers.page_markup import STATIC, declared

REPO = Path(__file__).resolve().parents[2]
CSS_PATH = STATIC / "styles.css"
DARK_SELECTOR = 'html[data-theme="dark"]'
BASE_COMMIT = "7ac50e5"  # frozen main: the 12 colour tokens that existed before the redesign
BASE_CSS_BYTES = 54_532  # styles.css when lane R6 started
ADDED_BYTES_MAX = 2_747  # D7: the dark block, tokens and toggle rules; 2_400 before R8-1
CSS_BYTES_MAX = 57_344  # the hard limit over the wire

COLOUR = re.compile(r"#[0-9A-Fa-f]{3,8}\b|\brgba?\(|\bhsla?\(")

# The light tokens as they were when lane R6 started (c02923a). The first 13 are the ones of frozen main.
LIGHT_AT_BASE = {
    "--fg": "#1B1B1B",
    "--bg": "#FFFFFF",
    "--muted": "#595959",
    "--danger": "#B00020",
    "--danger-bg": "#FDECEE",
    "--ok": "#1B5E20",
    "--amber-fg": "#5C3D00",
    "--amber-bg": "#FFF3CD",
    "--amber-border": "#B26A00",
    "--focus": "#0B57D0",
    "--line": "#D0D0D0",
    "--surface": "#F5F5F5",
    "--target": "48px",
}
LIGHT_SINCE_REDESIGN = {
    "--canvas": "#F3F5F2",
    "--halo-near": "rgba(27, 94, 32, 0.12)",
    "--halo-far": "rgba(27, 94, 32, 0.06)",
    "--ok-bg": "#E6F1E7",
    "--ok-ink": "#14471A",
    "--edge": "#6B6B6B",
    "--danger-ink": "#7A0016",
    "--notice-fg": "#17304F",
    "--notice-bg": "#E8EEF6",
    "--notice-edge": "#3A5F8F",
    "--s1": "4px",
    "--s2": "8px",
    "--s3": "12px",
    "--s4": "16px",
    "--s5": "24px",
    "--s6": "32px",
    "--s7": "48px",
    "--r1": "8px",
    "--r2": "12px",
    "--r3": "16px",
    "--e1": "0 1px 2px rgba(27, 27, 27, 0.12)",
    "--e2": "0 -2px 8px rgba(27, 27, 27, 0.14)",
    "--e3": "0 8px 24px rgba(27, 27, 27, 0.18)",
    "--gutter": "16px",
    "--orb": "128px",
    "--bar-h": "max(156px, var(--bar-live, 0px))",
    "--font": '"Hind", "Noto Sans Devanagari", system-ui, -apple-system, "Segoe UI", sans-serif',
}
# What lane R6 adds to the light block. Each gets the value the literal or the `--bg` it replaces had, so the
# light theme looks exactly as before: the two keyframe colours of the orb's pulse, and the colour of a label
# or glyph that stands on a green or red fill (it was `--bg`, which is a dark card in the dark theme).
NEW_LIGHT_COLOUR_TOKENS = {
    "--on-ok": "#FFFFFF",
    "--on-danger": "#FFFFFF",
    "--danger-edge": "#B00020",
    "--orb-off-ink": "#595959",
    "--pulse-on": "rgba(27, 94, 32, 0.45)",
    "--pulse-off": "rgba(27, 94, 32, 0)",
}
NEW_ICON_TOKENS = ("--i-moon", "--i-sun")

SURFACES = ("--canvas", "--bg", "--surface", "--ok-bg", "--amber-bg", "--notice-bg", "--danger-bg")
# (text or line colour, the surfaces it stands on, the floor in both themes, what it is)
PAIRS: tuple[tuple[str, tuple[str, ...], float, str], ...] = (
    ("--fg", SURFACES, 7.0, "body text"),
    ("--muted", SURFACES, 4.5, "muted grey and the English glosses"),
    ("--amber-fg", ("--canvas", "--bg", "--surface", "--amber-bg"), 4.5, "amber pill and row text"),
    ("--danger-ink", ("--danger-bg", "--bg"), 7.0, "text of the red banner body and the red chips"),
    ("--on-danger", ("--danger",), 7.0, "words on the solid red head"),
    (
        "--danger-edge",
        ("--canvas", "--bg", "--surface", "--danger-bg"),
        3.0,
        "the 3 px red edge of the banner and the red chips",
    ),
    ("--orb-off-ink", ("--line",), 3.0, "the mic glyph on the greyed orb"),
    ("--ok-ink", ("--ok-bg", "--bg"), 4.5, "done chip and ok toast"),
    ("--on-ok", ("--ok",), 4.5, "label of the green Save and Send buttons, glyph of the orb"),
    ("--notice-fg", ("--notice-bg", "--bg"), 4.5, "notice text"),
    ("--edge", ("--canvas", "--bg", "--surface"), 3.0, "borders of cards, rows, buttons, inputs"),
    ("--amber-border", ("--canvas", "--bg", "--amber-bg"), 3.0, "dashed amber edge"),
    (
        "--ok",
        ("--canvas", "--bg", "--ok-bg"),
        3.0,
        "green edge, logo and orb against what they stand on",
    ),
    ("--notice-edge", ("--canvas", "--bg", "--notice-bg"), 3.0, "slate-blue notice edge"),
    ("--focus", SURFACES, 3.0, "the focus ring"),
)
# `--line` is pinned at #D0D0D0 in the light theme (test_css_edges_and_type) and is used only for disabled
# controls and one dotted divider, so its 3 to 1 is asked of the dark theme, which is free to choose.
DARK_ONLY_PAIRS = (
    ("--line", ("--canvas", "--bg", "--surface"), 3.0, "pale line, disabled orb and edge"),
)


# ---- reading the sheet ----


def _css_text() -> str:
    return CSS_PATH.read_text(encoding="utf-8")


def _tokens(selector: str) -> dict[str, str]:
    return declared(selector)


def light() -> dict[str, str]:
    return _tokens(":root")


def dark() -> dict[str, str]:
    return _tokens(DARK_SELECTOR)


def theme_tokens(name: str) -> dict[str, str]:
    """The tokens a theme shows: the light block, with the dark block laid over it for dark."""
    return {**light(), **dark()} if name == "dark" else light()


def colour_token_names() -> list[str]:
    return sorted(name for name, value in light().items() if COLOUR.search(value))


def parse(value: str) -> tuple[int, int, int, float]:
    """(r, g, b, alpha) of a `#RRGGBB` or the first colour of an `rgba(...)` value."""
    value = value.strip()
    if value.startswith("#"):
        return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16), 1.0
    numbers = re.search(
        r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+)\s*)?\)", value
    )
    assert numbers, f"not a colour: {value}"
    alpha = float(numbers.group(4)) if numbers.group(4) is not None else 1.0
    return (
        int(float(numbers.group(1))),
        int(float(numbers.group(2))),
        int(float(numbers.group(3))),
        alpha,
    )


def _linear(channel: int) -> float:
    c = channel / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(colour: tuple[int, int, int, float]) -> float:
    r, g, b, _ = colour
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def ratio(one: str, other: str) -> float:
    high, low = sorted((luminance(parse(one)), luminance(parse(other))), reverse=True)
    return (high + 0.05) / (low + 0.05)


def over(top: str, ground: str) -> str:
    """`top` (with its alpha) laid over the opaque `ground`, as a `#RRGGBB`."""
    r, g, b, alpha = parse(top)
    gr, gg, gb, _ = parse(ground)
    mixed = [
        round(c * alpha + g0 * (1 - alpha)) for c, g0 in zip((r, g, b), (gr, gg, gb), strict=True)
    ]
    return "#{:02X}{:02X}{:02X}".format(*mixed)


def hls(colour: str) -> tuple[float, float, float]:
    """(hue in degrees, saturation 0..1, lightness 0..1)."""
    r, g, b, _ = parse(colour)
    hue, lightness, saturation = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return hue * 360, saturation, lightness


def chroma(colour: str) -> float:
    r, g, b, _ = parse(colour)
    return (max(r, g, b) - min(r, g, b)) / 255


def hue_gap(one: float, other: float) -> float:
    gap = abs(one - other) % 360
    return min(gap, 360 - gap)


def pair_rows(theme: str) -> list[tuple[str, str, float, float, str]]:
    """(text, surface, ratio, floor, what) of every named pair in the theme."""
    tokens = theme_tokens(theme)
    pairs = PAIRS + (DARK_ONLY_PAIRS if theme == "dark" else ())
    return [
        (text, surface, ratio(tokens[text], tokens[surface]), floor, what)
        for text, surfaces, floor, what in pairs
        for surface in surfaces
    ]


# ---- (a) the dark block overrides the colour tokens and nothing else ----


def test_the_dark_block_exists_and_is_the_only_rule_that_names_the_theme() -> None:
    assert dark(), 'no `html[data-theme="dark"]` block in the style sheet'
    assert _css_text().count("data-theme") == 1, (
        "the theme attribute is named by the one dark block only"
    )


def test_every_colour_token_has_a_dark_twin_and_no_other_token_is_overridden() -> None:
    names = colour_token_names()
    assert len(names) >= 29, names
    body = dark()
    assert body.pop("color-scheme", None) == "dark", "the dark block sets color-scheme: dark"
    assert sorted(body) == names, (
        f"missing: {sorted(set(names) - set(body))}, not a colour token: {sorted(set(body) - set(names))}"
    )
    assert light().get("color-scheme") == "light", ":root says color-scheme: light"


def test_the_dark_block_comes_after_the_light_tokens_and_holds_only_declarations() -> None:
    css = _css_text()
    assert css.index(DARK_SELECTOR) > css.index("--notice-edge:")
    block = css[css.index(DARK_SELECTOR) :]
    assert "{" not in block[block.index("{") + 1 : block.index("}")], (
        "no nested rule in the dark block"
    )


def test_the_dark_theme_is_never_chosen_by_the_system() -> None:
    for path in (CSS_PATH, STATIC / "index.html"):
        text = path.read_text(encoding="utf-8")
        assert "prefers-color-scheme" not in text, path.name
        assert not re.search(r'name\s*=\s*["\']color-scheme', text), path.name


# ---- (b) the named pairs, in both themes ----


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_named_pair_meets_its_floor(theme: str) -> None:
    rows = pair_rows(theme)
    assert len(rows) >= 45, len(rows)
    failed = [
        f"{text} on {surface} = {found:.2f} (floor {floor}, {what})"
        for text, surface, found, floor, what in rows
        if found < floor
    ]
    assert failed == [], f"{theme}: " + "; ".join(failed)


def test_the_dark_theme_is_calm_near_black_with_off_white_text() -> None:
    tokens = theme_tokens("dark")
    for name in ("--canvas", "--bg", "--surface"):
        assert parse(tokens[name])[:3] != (0, 0, 0), f"{name} is pure black"
        assert hls(tokens[name])[1] <= 0.2, f"{name} is not a calm, nearly grey tone"
    assert luminance(parse(tokens["--canvas"])) <= 0.02, "the canvas is not near-black"
    assert (
        luminance(parse(tokens["--canvas"]))
        < luminance(parse(tokens["--bg"]))
        < luminance(parse(tokens["--surface"]))
    ), "canvas, then cards, then the step above them, each one lighter"
    assert tokens["--fg"].upper() != "#FFFFFF", "text is off-white, never pure white"
    assert luminance(parse(tokens["--fg"])) >= 0.6


def test_the_dark_edge_and_line_are_a_step_apart() -> None:
    tokens = theme_tokens("dark")
    assert ratio(tokens["--edge"], tokens["--bg"]) > ratio(tokens["--line"], tokens["--bg"]), (
        "the edge is the stronger of the two"
    )


def test_the_light_line_is_the_pinned_pale_grey_that_only_disabled_things_use() -> None:
    assert light()["--line"] == "#D0D0D0"
    assert ratio(light()["--line"], light()["--bg"]) < 3.0, (
        "this is why the 3 to 1 is asked of dark only"
    )


# ---- the red banner stays the most dominant thing ----


def test_the_red_head_keeps_a_saturated_red_with_near_white_words_in_both_themes() -> None:
    for theme in ("light", "dark"):
        tokens = theme_tokens(theme)
        hue, saturation, _ = hls(tokens["--danger"])
        assert hue >= 345 or hue <= 5, f"{theme}: the head is not red ({hue:.0f} degrees)"
        assert saturation >= 0.55, f"{theme}: the head is not saturated ({saturation:.2f})"
        assert ratio(tokens["--on-danger"], tokens["--danger"]) >= 7.0, theme
        assert luminance(parse(tokens["--on-danger"])) >= 0.9, (
            f"{theme}: the head's words are not near-white"
        )
    tokens = theme_tokens("dark")
    for name in ("--danger-bg", "--danger-ink"):
        assert hls(tokens[name])[0] >= 340 or hls(tokens[name])[0] <= 10, name
    assert luminance(parse(tokens["--danger-bg"])) < 0.03, (
        "the body of the banner is a dark red tint"
    )
    assert ratio(tokens["--danger-ink"], tokens["--danger-bg"]) >= 7.0


def test_the_red_head_is_clearly_the_most_saturated_fill_on_the_dark_screen() -> None:
    tokens = theme_tokens("dark")
    fills = [
        "--ok",
        "--ok-bg",
        "--amber-bg",
        "--notice-bg",
        "--danger-bg",
        "--surface",
        "--bg",
        "--canvas",
    ]
    head = chroma(tokens["--danger"])
    for name in fills:
        assert head >= chroma(tokens[name]) + 0.15, f"{name} is as colourful as the red head"


# ---- (c) meaning keeps its hue family ----


CHROMATIC_FLOOR = (
    0.25  # a light twin with less saturation than this is a grey: it has no hue to keep
)
MAX_HUE_GAP = 15.0


def test_each_dark_colour_stays_within_15_degrees_of_its_light_twin() -> None:
    light_tokens, dark_tokens = light(), dark()
    checked = []
    for name in colour_token_names():
        if "rgba" in light_tokens[name]:  # shadows, halo, pulse: checked below
            continue
        if hls(light_tokens[name])[1] < CHROMATIC_FLOOR:
            continue
        checked.append(name)
        gap = hue_gap(hls(light_tokens[name])[0], hls(dark_tokens[name])[0])
        assert gap <= MAX_HUE_GAP, (
            f"{name}: {light_tokens[name]} -> {dark_tokens[name]} is {gap:.0f} degrees off"
        )
    assert len(checked) >= 12, checked


def test_the_halo_and_the_pulse_stay_green_and_the_shadows_stay_black() -> None:
    light_tokens, dark_tokens = light(), dark()
    for name in ("--halo-near", "--halo-far", "--pulse-on", "--pulse-off"):
        gap = hue_gap(hls(light_tokens[name])[0], hls(dark_tokens[name])[0])
        assert gap <= MAX_HUE_GAP, f"{name} is {gap:.0f} degrees off its light twin"
    for name in ("--e1", "--e2", "--e3"):
        r, g, b, alpha = parse(dark_tokens[name])
        assert max(r, g, b) <= 16, f"{name}: a dark theme shadow is black"
        assert alpha >= 0.4, f"{name}: {alpha} is too faint to part a card from a dark field"
        assert alpha > parse(light_tokens[name])[3], name


def test_no_other_meaning_wears_the_red_or_the_amber_of_a_different_meaning() -> None:
    tokens = theme_tokens("dark")
    for name in (
        "--ok",
        "--ok-bg",
        "--ok-ink",
        "--notice-fg",
        "--notice-bg",
        "--notice-edge",
        "--focus",
    ):
        hue = hls(tokens[name])[0]
        assert 60 <= hue <= 300, f"{name} is in the red or amber range ({hue:.0f} degrees)"
    for name in ("--amber-fg", "--amber-bg", "--amber-border"):
        assert 25 <= hls(tokens[name])[0] <= 55, name


def test_the_halo_and_the_pulse_are_at_least_as_visible_on_dark_as_on_light() -> None:
    light_tokens, dark_tokens = theme_tokens("light"), theme_tokens("dark")
    for name in ("--halo-near", "--halo-far"):
        on_light = ratio(over(light_tokens[name], light_tokens["--bg"]), light_tokens["--bg"])
        on_dark = ratio(over(dark_tokens[name], dark_tokens["--bg"]), dark_tokens["--bg"])
        assert on_dark >= on_light, f"{name}: {on_dark:.3f} on dark, {on_light:.3f} on light"
    on_light = ratio(over(light_tokens["--pulse-on"], light_tokens["--bg"]), light_tokens["--bg"])
    on_dark = ratio(over(dark_tokens["--pulse-on"], dark_tokens["--bg"]), dark_tokens["--bg"])
    assert on_dark >= on_light
    assert parse(dark_tokens["--pulse-off"])[3] == 0 and parse(light_tokens["--pulse-off"])[3] == 0
    assert parse(dark_tokens["--pulse-off"])[:3] == parse(dark_tokens["--pulse-on"])[:3], (
        "the pulse fades from the colour it starts in, not through grey"
    )


def test_the_flash_and_the_focus_ring_use_the_focus_token_which_is_light_blue_on_dark() -> None:
    assert declared("#record-rows > div.flash").get("outline") == "3px solid var(--focus)"
    assert declared(":focus-visible").get("outline") == "3px solid var(--focus)"
    assert theme_tokens("light")["--focus"] == "#0B57D0", "light keeps its blue"
    assert hls(theme_tokens("dark")["--focus"])[2] >= 0.6, "the dark ring is a light blue"


# ---- (d) no colour literal outside the two token blocks ----


def _without_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _without_block(text: str, opener: str) -> str:
    start = text.index(opener)
    end = text.index("}", start) + 1
    return text[:start] + text[end:]


def test_no_colour_literal_stands_outside_the_two_token_blocks() -> None:
    text = _without_comments(_css_text())
    rest = _without_block(_without_block(text, DARK_SELECTOR), ":root {\n  --fg:")
    found = COLOUR.findall(rest)
    assert found == [], f"colour literals outside the token blocks: {found}"


def test_the_orb_pulse_reads_its_two_colours_from_tokens() -> None:
    text = _without_comments(_css_text())
    keyframes = text[text.index("@keyframes orb-pulse") : text.index("#mic-caption")]
    assert "var(--pulse-on)" in keyframes and "var(--pulse-off)" in keyframes


def test_a_label_on_a_green_or_red_fill_is_never_written_in_the_card_colour() -> None:
    expected = {
        "#confirm-button": "var(--on-ok)",
        "#confirm-button .gloss": "var(--on-ok)",
        "#numfix-send": "var(--on-ok)",
        "#numfix-send .gloss": "var(--on-ok)",
        "#mic-button::after": "var(--on-ok)",
        ".danger-head": "var(--on-danger)",
        ".danger-head .gloss": "var(--on-danger)",
    }
    for selector, token in expected.items():
        assert declared(selector).get("color") == token, selector


# ---- (e) the light theme is the one that was there ----


def test_the_light_tokens_are_exactly_what_they_were_plus_the_new_colour_tokens() -> None:
    tokens = light()
    pinned = {**LIGHT_AT_BASE, **LIGHT_SINCE_REDESIGN, **NEW_LIGHT_COLOUR_TOKENS}
    for name, value in pinned.items():
        assert tokens.get(name) == value, f"{name}: {tokens.get(name)!r} is not {value!r}"
    extra = sorted(
        name
        for name in tokens
        if name not in pinned and name != "color-scheme" and not name.startswith("--i-")
    )
    assert extra == [], f"tokens the light block did not have before: {extra}"
    icons = sorted(name for name in tokens if name.startswith("--i-"))
    assert set(NEW_ICON_TOKENS) <= set(icons), "the moon and the sun are in the icon block"


def test_the_twelve_colour_tokens_of_frozen_main_are_unchanged_in_the_light_block() -> None:
    result = subprocess.run(
        ["git", "show", f"{BASE_COMMIT}:app/static/styles.css"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.skip(f"commit {BASE_COMMIT} is not in this clone; the same values are pinned above")
    base_block = re.search(r":root\s*\{([^}]*)\}", result.stdout)
    assert base_block
    base = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", base_block.group(1)))
    assert len(base) == len(LIGHT_AT_BASE)
    tokens = light()
    for name, value in base.items():
        assert tokens.get(name) == value.strip(), name
        assert LIGHT_AT_BASE[name] == value.strip(), name


# ---- (f) size ----


def test_the_dark_theme_fits_in_its_byte_budget() -> None:
    size = len(CSS_PATH.read_bytes())
    assert size <= CSS_BYTES_MAX, f"styles.css is {size} bytes, the limit is {CSS_BYTES_MAX}"
    assert size - BASE_CSS_BYTES <= ADDED_BYTES_MAX, (
        f"lane R6 added {size - BASE_CSS_BYTES} bytes, the budget is {ADDED_BYTES_MAX}"
    )
