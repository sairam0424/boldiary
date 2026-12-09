// The rest of the About sheet's backdrop rule, kept out of about-sheet.js: WHEN the sheet was shown and WHERE
// each press began. Both are remembered per dialog in a WeakMap, the clock is handed in, and nothing runs at
// import time. Why it exists: right after showModal() the whole viewport hit-tests as the dialog's backdrop, so
// the second click of a double click on the trigger lands on it; and a text selection that begins inside the
// sheet and ends outside it reports the dialog as the target of a click made outside its box.
export const SETTLE_MS = 400; // a backdrop click this soon after the open is the tail of the opening gesture
export const clock = () => Date.now();
const openedAt = new WeakMap();
const pressedOutside = new WeakMap();

// True when the point lies beyond the dialog's box, false when it lies on or inside it, null when the dialog
// gives no box or the event gives no finite point (then nothing may be concluded from it).
export function isOutside(dialog, point) {
  const box = typeof dialog.getBoundingClientRect === "function" ? dialog.getBoundingClientRect() : null;
  const { clientX: x, clientY: y } = point;
  if (!box || !Number.isFinite(x) || !Number.isFinite(y)) return null;
  return x < box.left || x > box.right || y < box.top || y > box.bottom;
}

// Called when the sheet is shown: the open time starts again and an older press is forgotten.
export function markOpened(dialog, now = clock) {
  openedAt.set(dialog, now());
  pressedOutside.delete(dialog);
}

// A click is the tail of the opening gesture when it is the 2nd or later click of a series (event.detail) or
// comes within SETTLE_MS of the open. A sheet with no recorded open time is not settling.
export function isSettling(dialog, event, now = clock) {
  if (event.detail > 1) return true;
  const at = openedAt.get(dialog);
  return at !== undefined && now() - at < SETTLE_MS;
}

// The `pointerdown` of the dialog (it bubbles up from every child too): did the press begin outside the box?
export function onSheetPointerDown(event, dialog) {
  const outside = isOutside(dialog, event);
  if (outside === null) pressedOutside.delete(dialog);
  else pressedOutside.set(dialog, outside);
}

// The recorded press: true, false, or undefined when there is none. The click that follows uses it up.
export function takePress(dialog) {
  const outside = pressedOutside.get(dialog);
  pressedOutside.delete(dialog);
  return outside;
}
