"""Page-side measurements for the browser tests of the notices.

Each constant is a function body for `page.evaluate`. They read what a person sees (the visible notices, the
sentences printed twice near each other, the text a notice stands over), never today's date, and write nothing.
"""

from __future__ import annotations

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
