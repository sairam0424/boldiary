"""The height of the About sheet at 1280x720 with the sample picker collapsed (lane R7 tier P1, R7-5b1).

The three story labels are long: a visible 3-up picker would push the dialog past the window, so the picker is a
native `<details>` that is collapsed by default, and the probe and close buttons stand side by side. This file
computes the dialog's border box from the REAL inputs (the markup, `hi.json`, the two style sheets, the bundled
Hind files and the clip manifest) with a model in which every text is wrapped greedily at its spaces by its
advance widths (no shaping, no browser: the same method as test_theme_toggle.py and test_judge_strip_css.py), and
pins three things:

* the model reproduces the brief's figure for today's stacked sheet (about 570 px), so it is not made up;
* the sheet with the picker CLOSED fits 1280x720 (688 px usable) with a 24 px safety margin, with an empty result
  line and with the blocked line shown;
* the labels are shown in full (the sample marker stays); with the picker OPEN no label wraps to more than three lines, and if the open sheet is taller than the window
  it scrolls INSIDE itself (`max-height` and `overflow-y: auto`), which is accepted only because the user opened it.

An estimate from the files, not a measurement: the muted batch measures the real figure.
"""

from __future__ import annotations

import functools
import json
import re

from fontTools.ttLib import TTFont

from tests.helpers.judge_sheet import STATIC, css_length, judge_declared
from tests.helpers.page_markup import declared, index_html

HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
HTML = index_html()
TOKENS = declared(":root")
FONT_FILES = {400: "Hind-Regular", 500: "Hind-Medium", 600: "Hind-SemiBold", 700: "Hind-Bold"}
WINDOW_W, WINDOW_H = 1280, 720
WINDOW_MARGIN = 32  # `max-height: calc(100dvh - 32px)` of the sheet
SAFETY = 24
TODAY = 570.0  # the brief's figure for the sheet as it stood before the picker
TODAY_TOLERANCE = 25.0
MAX_OPEN_OVERSHOOT = 24.0  # how far the OPEN sheet (full labels) may exceed the window before it scrolls inside itself
MARKER = 24.0  # the room the disclosure triangle takes at the start of the summary's first line
GLOSS = re.compile(r'<small class="gloss" lang="en">([^<]*)</small>')
ROW = re.compile(
    r'<div class="about-row"><p data-i18n="([\w.]+)">[^<]*</p>'
    r'<small class="gloss" lang="en">([^<]*)</small></div>'
)


def _px(value: str) -> float:
    return css_length(value, TOKENS)


@functools.cache
def _font(weight: int) -> TTFont:
    return TTFont(STATIC / "fonts" / f"{FONT_FILES[weight]}.woff2")


def _width(weight: int, size: float, text: str) -> float:
    font = _font(weight)
    cmap, hmtx = font.getBestCmap(), font["hmtx"]
    return sum(hmtx[cmap[ord(c)]][0] for c in text) * size / font["head"].unitsPerEm


def _lines(weight: int, size: float, text: str, box: float) -> int:
    """How many lines `text` takes in a box `box` px wide, wrapped greedily at its spaces."""
    count, used, space = 1, 0.0, _width(weight, size, " ")
    for word in text.split():
        word_width = _width(weight, size, word)
        if used == 0:
            used = word_width
        elif used + space + word_width <= box:
            used += space + word_width
        else:
            count, used = count + 1, word_width
    return count


def _text(weight: int, size: float, line_height: float, text: str, box: float) -> float:
    return _lines(weight, size, text, box) * size * line_height


def _gloss_after(marker: str) -> str:
    match = GLOSS.search(HTML, HTML.index(marker))
    assert match, marker
    return match.group(1)


def _clip_labels() -> list[tuple[str, str]]:
    """(label_hi, label_en) of the story clips exactly as the manifest gives them: the picker shows them in full."""
    source = (STATIC / "modules" / "sample-picker.js").read_text(encoding="utf-8")
    listed = re.search(r"STORY_IDS = Object\.freeze\(\[(.*?)\]\)", source, re.S)
    assert listed, "sample-picker.js lists STORY_IDS"
    ids = re.findall(r'"(\w+)"', listed[1])
    manifest = json.loads(
        (STATIC.parents[1] / "fixtures" / "audio" / "manifest.json").read_text("utf-8")
    )
    clips = {c["id"]: c for c in (manifest["clips"] if isinstance(manifest, dict) else manifest)}
    return [(clips[i]["label_hi"], clips[i]["label_en"]) for i in ids]


def _content_width() -> float:
    sheet = judge_declared("#about-sheet")
    match = re.fullmatch(r"min\((\d+)px, calc\(100vw - (\d+)px\)\)", sheet["width"])
    assert match, sheet["width"]
    cap, gutter = match.groups()
    return min(int(cap), WINDOW_W - int(gutter)) - _frame()


def _frame() -> float:
    sheet = judge_declared("#about-sheet")
    return 2 * _px(sheet["padding"]) + 2 * _px(sheet["border"].split()[0])


def _button(hindi: str, gloss: str, width: float, *, size: float, min_height: float) -> float:
    base = declared("button")
    pad_y, pad_x = (_px(v) for v in base["padding"].split())
    border = _px(base["border"].split()[0])
    inner = width - 2 * pad_x - 2 * border
    hindi_height = _text(600, size, float(base["line-height"]), hindi, inner)
    gloss_height = _text(
        400,
        _px(declared(".gloss")["font-size"]),
        float(declared(".gloss")["line-height"]),
        gloss,
        inner,
    )
    return max(min_height, 2 * pad_y + 2 * border + hindi_height + gloss_height)


def _gloss_text(text: str, box: float) -> float:
    gloss = declared(".gloss")
    return _text(400, _px(gloss["font-size"]), float(gloss["line-height"]), text, box)


def _parts(
    *, picker_open: bool = False, result: tuple[str, str] | None = None, stacked: bool = False
) -> dict[str, float]:
    width = _content_width()
    title = judge_declared("#about-title")
    row_p, row_box = judge_declared(".about-row p"), judge_declared(".about-row")
    parts: dict[str, float] = {}
    parts["title"] = (
        _text(700, _px(title["font-size"]), float(title["line-height"]), HI["about.open"], width)
        + _gloss_text(_gloss_after('<h2 id="about-title"'), width)
        + _px(title["margin"].split()[2])
    )
    parts["rows"] = sum(
        _text(600, _px(row_p["font-size"]), float(row_p["line-height"]), HI[key], width)
        + _gloss_text(gloss, width)
        + _px(row_box["margin-bottom"])
        for key, gloss in ROW.findall(HTML)
    )
    probe_min = _px(judge_declared("#about-probe")["min-height"])
    close_min = _px(declared("button")["min-height"])
    probe_gloss, close_gloss = (
        _gloss_after('<button id="about-probe"'),
        _gloss_after('<button id="about-close"'),
    )
    if (
        stacked
    ):  # the sheet as it stood before the picker: probe, result line, close, one under the other
        probe = _button(HI["about.probe"], probe_gloss, width, size=20, min_height=probe_min)
        close = _button(HI["numfix.close"], close_gloss, width, size=20, min_height=close_min)
        parts["buttons"] = probe + close
    else:
        gap = _px(judge_declared(".about-actions")["gap"])
        column = (width - gap) / 2
        probe = _button(HI["about.probe"], probe_gloss, column, size=20, min_height=probe_min)
        close = _button(HI["numfix.close"], close_gloss, column, size=20, min_height=close_min)
        parts["buttons"] = max(probe, close)  # grid items stretch to the taller one
        parts["picker"] = _picker(width, picker_open)
    line = judge_declared("#about-result")
    filled = 0.0
    if result:
        filled = _text(600, _px(line["font-size"]), float(line["line-height"]), result[0], width)
        filled += _gloss_text(result[1], width)
    margin = _px(line["margin"].split()[0])
    parts["result"] = max(_px(line["min-height"]), filled) + 2 * margin
    parts["frame"] = _frame()
    return parts


def _picker(width: float, is_open: bool) -> float:
    summary = judge_declared("#about-samples > summary")
    size, line_height = _px(summary["font-size"]), float(summary["line-height"])
    gloss = _gloss_after('<summary id="about-pick"')
    height = max(
        _px(summary["min-height"]),
        _text(600, size, line_height, HI["about.pick"], width - MARKER)
        + _gloss_text(gloss, width - MARKER),
    )
    if is_open:
        height += _px(judge_declared("#about-samples[open] > summary")["margin-bottom"])
        gap = _px(judge_declared("#about-samples ul")["gap"])
        button = judge_declared("#about-samples button")
        column = (width - 2 * gap) / 3
        height += max(
            _button(
                hi, en, column, size=_px(button["font-size"]), min_height=_px(button["min-height"])
            )
            for hi, en in _clip_labels()
        )
    return height + _px(judge_declared("#about-samples")["margin-bottom"])


def box_height(
    *, picker_open: bool = False, result: tuple[str, str] | None = None, stacked: bool = False
) -> float:
    return sum(_parts(picker_open=picker_open, result=result, stacked=stacked).values())


BLOCKED = (HI["about.blocked"], HI["about.blocked_gloss"])
USABLE = WINDOW_H - WINDOW_MARGIN


def test_the_model_gives_the_briefs_figure_for_the_sheet_as_it_stood() -> None:
    today = box_height(stacked=True)
    assert abs(today - TODAY) <= TODAY_TOLERANCE, f"{today:.1f} px against the brief's {TODAY}"


def test_the_closed_sheet_fits_the_window_with_a_safety_margin_with_or_without_the_result() -> None:
    for result in (None, BLOCKED):
        height = box_height(result=result)
        assert height <= USABLE - SAFETY, (
            f"{height:.1f} px, room {USABLE - SAFETY} (result {bool(result)})"
        )


def test_the_actions_row_is_shorter_than_the_two_buttons_one_under_the_other() -> None:
    assert _parts()["buttons"] < _parts(stacked=True)["buttons"]


def test_the_collapsed_picker_costs_less_than_the_row_it_saves_plus_the_room_it_was_given() -> None:
    closed, today = box_height(), box_height(stacked=True)
    assert closed <= today + 12, f"closed {closed:.1f} px, today {today:.1f} px"


def test_with_the_picker_open_no_label_wraps_to_more_than_three_lines() -> None:
    width = _content_width()
    button, gap = (
        judge_declared("#about-samples button"),
        _px(judge_declared("#about-samples ul")["gap"]),
    )
    base = declared("button")
    pad_x, border = _px(base["padding"].split()[1]), _px(base["border"].split()[0])
    inner = (width - 2 * gap) / 3 - 2 * pad_x - 2 * border
    for hindi, english in _clip_labels():
        assert _lines(600, _px(button["font-size"]), hindi, inner) <= 3, hindi
        assert _lines(400, _px(declared(".gloss")["font-size"]), english, inner) <= 3, english


def test_a_sheet_that_is_too_tall_open_scrolls_inside_itself() -> None:
    sheet = judge_declared("#about-sheet")
    assert (
        sheet["max-height"] == f"calc(100dvh - {WINDOW_MARGIN}px)" and sheet["overflow-y"] == "auto"
    )
    assert box_height(picker_open=True) > box_height(), "opening the picker only ever adds height"


def test_with_the_full_labels_the_open_sheet_overshoots_the_window_by_less_than_one_text_row() -> (
    None
):
    """The labels keep their sample marker (lane R75c2): the model gives 685.6 px, 705.4 px with the blocked line."""
    for result in (None, BLOCKED):
        over = box_height(picker_open=True, result=result) - USABLE
        assert over <= MAX_OPEN_OVERSHOOT, f"{over:.1f} px over the {USABLE} px the window allows"


def test_the_three_full_labels_make_buttons_of_the_same_height_in_the_model() -> None:
    column = (_content_width() - 2 * _px(judge_declared("#about-samples ul")["gap"])) / 3
    button = judge_declared("#about-samples button")
    heights = {
        round(
            _button(
                hi, en, column, size=_px(button["font-size"]), min_height=_px(button["min-height"])
            ),
            1,
        )
        for hi, en in _clip_labels()
    }
    assert heights == {115.6}, heights
