"""Page-side measurements and the shift rule for the browser tests of the notices and of the offline pill.

The strings named `*_JS` are function bodies or expressions for `page.evaluate`: they read what a person sees
(the visible notices, the sentences printed twice near each other, the text a notice stands over, where the
chips of the status strip stand), never today's date, and write nothing. The numeric constants (the sentence
and distance limits, `SHIFT_MAX_PX`, `ONE_ROW_FROM_PX`, `PILL_ROW_MAX_PX`) are the limits the tests judge with,
and `offline_shift_failures` is the rule that uses them.
"""

from __future__ import annotations

from collections.abc import Iterable

# A sentence is printed twice when a text of at least this many characters is on the screen in two places
# closer than DUPLICATE_RANGE_PX to each other.
MIN_SENTENCE_CHARS = 8
DUPLICATE_RANGE_PX = 150

# Every visible piece of text, with the box it fills and the element it belongs to. The engine's own report
# (two lines of "available / not available" in a table-like strip) is a list of values, not a sentence, and so
# are the two lists of households and of saved visits, which repeat a kind of visit row after row (`skip`).
_PIECES = """
const pieces = (skip = '') => {
  const found = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.textContent.replace(/\\s+/g, ' ').trim();
    const element = node.parentElement;
    if (!text || !element || element.closest('script, style, canvas, #engine-status' + skip)) continue;
    const style = getComputedStyle(element);
    if (style.visibility === 'hidden' || style.display === 'none' || parseFloat(style.opacity) === 0) continue;
    const own = element.getBoundingClientRect();
    if (own.width <= 2 && own.height <= 2) continue; // drawn for a screen reader only
    const range = document.createRange();
    range.selectNodeContents(node);
    const boxes = [...range.getClientRects()].filter((box) => box.width > 1 && box.height > 1);
    if (!boxes.length) continue;
    const rect = {
      left: Math.min(...boxes.map((box) => box.left)), top: Math.min(...boxes.map((box) => box.top)),
      right: Math.max(...boxes.map((box) => box.right)), bottom: Math.max(...boxes.map((box) => box.bottom)),
    };
    const inWindow = rect.bottom > 0 && rect.top < innerHeight && rect.right > 0 && rect.left < innerWidth;
    if (inWindow) found.push({ text, element, rect });
  }
  return found;
};
"""

# The notices of the page that are on the screen now: they hold words, have a box, and are in the window.
VISIBLE_NOTICES_JS = """() => {
  const inWindow = (r) => r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
  return ['error-banner', 'card-alert', 'toast', 'net-banner'].filter((id) => {
    const element = document.getElementById(id);
    if (!element || element.hidden || !element.textContent.trim()) return false;
    const style = getComputedStyle(element);
    return style.display !== 'none' && style.visibility !== 'hidden' && inWindow(element.getBoundingClientRect());
  });
}"""

# [text, distance in px] for every sentence printed twice within DUPLICATE_RANGE_PX of itself.
DUPLICATES_JS = (
    "(args) => {"
    + _PIECES
    + """
  const all = pieces(', #household-list, #saved-list, #record-rows').filter((piece) => piece.text.length >= args.minChars);
  const found = [];
  for (let i = 0; i < all.length; i += 1) {
    for (let j = i + 1; j < all.length; j += 1) {
      const a = all[i], b = all[j];
      if (a.text !== b.text || a.element === b.element) continue;
      const dx = Math.max(0, a.rect.left - b.rect.right, b.rect.left - a.rect.right);
      const dy = Math.max(0, a.rect.top - b.rect.bottom, b.rect.top - a.rect.bottom);
      const distance = Math.hypot(dx, dy);
      if (distance < args.range) found.push([a.text, Math.round(distance)]);
    }
  }
  return found;
}"""
)

# The text that the given notice parts stand over: pieces outside them whose box meets theirs and where
# the notice is what is painted. Each is [text, overlap in px squared]. `scope` (a selector) narrows it to the
# text inside one element, for a page whose red banner keeps its place and so leaves the lower rows under the bar.
COVERED_JS = (
    "(args) => {"
    + _PIECES
    + """
  const parts = args.ids.map((id) => document.getElementById(id)).filter((element) => element && !element.hidden);
  const scope = args.scope ? document.querySelector(args.scope) : null;
  const covered = [];
  for (const piece of pieces()) {
    if (parts.some((part) => part.contains(piece.element))) continue;
    if (scope && !scope.contains(piece.element)) continue;
    for (const part of parts) {
      const box = part.getBoundingClientRect();
      const left = Math.max(box.left, piece.rect.left), right = Math.min(box.right, piece.rect.right);
      const top = Math.max(box.top, piece.rect.top), bottom = Math.min(box.bottom, piece.rect.bottom);
      if (right - left <= 1 || bottom - top <= 1) continue;
      const top_element = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
      if (top_element && part.contains(top_element)) covered.push([piece.text, Math.round((right - left) * (bottom - top))]);
    }
  }
  return covered;
}"""
)

# Where the danger banner stands, in the window.
BANNER_BOX_JS = """() => {
  const banner = document.getElementById('danger-banner');
  if (!banner || banner.hidden) return null;
  const box = banner.getBoundingClientRect();
  return { top: box.top, bottom: box.bottom, height: innerHeight };
}"""

# The box of one element, and the window it is in.
BOX_JS = """(selector) => {
  const element = document.querySelector(selector);
  const box = element.getBoundingClientRect();
  return { left: box.left, top: box.top, right: box.right, bottom: box.bottom, width: box.width, height: box.height,
           windowHeight: innerHeight, windowWidth: innerWidth };
}"""

# What a notice's own icon is: the computed mask of its ::before, and the mask each named icon token makes.
ICON_JS = """(args) => {
  const mask = (style) => style.maskImage || style.webkitMaskImage || '';
  const probe = document.createElement('i');
  document.body.append(probe);
  const token = (name) => { probe.style.maskImage = 'var(' + name + ')'; return mask(getComputedStyle(probe)); };
  const tokens = Object.fromEntries(args.names.map((name) => [name, token(name)]));
  probe.remove();
  const own = mask(getComputedStyle(document.querySelector(args.selector), '::before'));
  return { own, tokens };
}"""


# ---- what the offline pill may move (judged by test_ui_judge_pill.py) ----
#
# `#offline-ok` is drawn only while the line is offline. It is a new box in the wrapping flex row `#status-pills`,
# and where the drawn chips do not share one row it wraps onto a row of its own: the blocks after the strip (the
# engine report, the note) then move down by that row. Whether the chips share one row depends on the width of
# each of them, and the status chip's text depends on whether the app has a speech engine (the e2e fixture app has
# none unless BOLDIARY_URL is set; its idle chip then says "not available" and is about 300 px wide), so the
# pill test MEASURES it (`ONE_ROW_JS`) and passes the answer to `offline_shift_failures`; the viewport width
# `ONE_ROW_FROM_PX` is only the fallback for a caller that does not measure. Chip widths of 254, 145 and 199 px
# (about 614 px with their gaps) are an ESTIMATE from CSS arithmetic; the only chip measured so far is
# `#demo-chip`, 239.1 x 26 px (ux/design/r6/ac-extra-L.json): the first muted batch prints the others.
# The three browser tests of the offline NOTICE (idle_fit, phone_header, notice_clear) do not use this rule: they
# hold the pill shown in both snapshots, keep it in their position lists (so the pill itself may move 1 px at
# most too) and keep the strict rule (1 px, every element, every width). Only the test of the pill's own
# appearance measures three things and judges them with `offline_shift_failures`:
#   - `BELOW_PILLS_JS`, a page-side test that is true for an element after `#status-pills` and outside it; the test
#     puts it in its list of positions (the pill and the notice stay out of that list);
#   - `PILLS_BOTTOM_JS`, read before and after going offline: the difference is G, the growth of `#status-pills`;
#   - `ONE_ROW_JS`, read offline with the pill shown: do the drawn chips and their gaps fit the strip in one row?
SHIFT_MAX_PX = 1  # the old bound: nothing that was there may move more than this
# The FALLBACK of `offline_shift_failures` (`one_row=None`): from this viewport width the chips are expected to
# share one row. An estimate from CSS arithmetic (three chips about 614 px, room W - 82 px) that does not know the
# status text, so the pill test measures instead. This is the only place the number is written.
ONE_ROW_FROM_PX = 853
# The most G may be at any width: one chip row. A conservative ESTIMATE from CSS arithmetic (a chip about 26 px
# high + the 8 px gap + 10 px of slack = 44 px), UNMEASURED: the first muted batch prints G (the test's
# `offline_pill_growth` line) and this number is then set from the measurement.
PILL_ROW_MAX_PX = 44

PILLS_BOTTOM_JS = "() => document.getElementById('status-pills').getBoundingClientRect().bottom"
BELOW_PILLS_JS = (
    "((pills) => (el) => !pills.contains(el)"
    " && (pills.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0)"
    "(document.getElementById('status-pills'))"
)
# Do the DRAWN children of `#status-pills` fit one row? `widths` are their boxes in document order (a child with
# no box, such as the pill while it is hidden, is not counted and adds no gap), `gap` is the computed column gap
# of the strip ('normal' is none), `client` is the width of the strip. `one_row` is true when the widths plus
# the gaps between them (n - 1 of them) do not exceed `client`; the strip has no padding (styles.css).
ONE_ROW_JS = (
    "() => {"
    " const strip = document.getElementById('status-pills');"
    " const gap = parseFloat(getComputedStyle(strip).columnGap) || 0;"
    " const widths = [...strip.children].map((el) => el.getBoundingClientRect())"
    ".filter((box) => box.width > 0 && box.height > 0).map((box) => box.width);"
    " const need = widths.reduce((sum, width) => sum + width, 0) + gap * Math.max(0, widths.length - 1);"
    " return { one_row: need <= strip.clientWidth, widths, gap, client: strip.clientWidth };"
    "}"
)

Move = tuple[str, float, float, bool]  # (element name, dx, dy, after the strip and outside it)


def offline_shift_failures(
    moves: Iterable[Move],
    growth: float,
    width: int,
    max_growth: float = PILL_ROW_MAX_PX,
    one_row: bool | None = None,
) -> list[str]:
    """What moved more than the offline pill's own row allows; an empty list when nothing did.

    `growth` is G, the change of the bottom edge of `#status-pills` between online and offline, and `width` is the
    viewport width. G itself may be at most `max_growth` (one chip row, `PILL_ROW_MAX_PX`) at every width.
    Every element before the pill or inside the strip may move at most `SHIFT_MAX_PX` either way.
    Every element after the strip may move at most `SHIFT_MAX_PX` sideways and down by 0 to G + `SHIFT_MAX_PX`.
    When the chips share one row, G itself may be at most `SHIFT_MAX_PX` and every element, below the strip too,
    keeps the old rule of at most `SHIFT_MAX_PX` either way. `one_row` says whether they do: a caller that
    measured it (`ONE_ROW_JS`) passes True or False, which decides at every width; None (the default) falls back
    to the viewport rule, one row from `ONE_ROW_FROM_PX` wide.
    """
    shares_one_row = width >= ONE_ROW_FROM_PX if one_row is None else one_row
    basis = (
        f"expected from {ONE_ROW_FROM_PX} px wide, {width} px here"
        if one_row is None
        else "measured on the page"
    )
    failures: list[str] = []
    if shares_one_row and growth > SHIFT_MAX_PX:
        failures.append(
            f"#status-pills grew by G = {growth:.1f} px: its chips share one row ({basis}),"
            f" so it may grow {SHIFT_MAX_PX} px at most"
        )
    if growth > max_growth:
        failures.append(
            f"#status-pills grew by G = {growth:.1f} px: more than one chip row, the cap is {max_growth:.0f} px"
        )
    for name, dx, dy, below in moves:
        low, high = (
            (0.0, growth + SHIFT_MAX_PX)
            if below and not shares_one_row
            else (-SHIFT_MAX_PX, SHIFT_MAX_PX)
        )
        if abs(dx) > SHIFT_MAX_PX or not low <= dy <= high:
            failures.append(
                f"{name}: dx {dx:.1f}, dy {dy:.1f} (dx within {SHIFT_MAX_PX}, dy within {low:.1f} to"
                f" {high:.1f}, G = {growth:.1f})"
            )
    return failures
