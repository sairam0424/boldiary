// The About sheet is a native <dialog>: the browser already handles Esc, the focus trap and the dimmed backdrop.
// These helpers add the rest: where the focus goes on open and on close, a click on the backdrop, and the
// result line. Pure: the dialog, the trigger and the line are handed in, and nothing runs at import time.
import { clock, isOutside, isSettling, markOpened, takePress } from "./about-pointer.js";

export const TITLE_ID = "about-title";
const triggers = new WeakMap();

export function focusOn(element) {
  if (element && typeof element.focus === "function") element.focus({ preventScroll: true });
}

// Show the sheet as a modal (once), remember what opened it, and put the focus on the heading (tabindex -1).
export function openSheet(dialog, trigger, now = clock) {
  if (!dialog.open) {
    dialog.showModal();
    markOpened(dialog, now);
  }
  if (trigger) triggers.set(dialog, trigger);
  focusOn(dialog.querySelector(`#${TITLE_ID}`));
}

// The `close` event of the dialog, which Esc and every other way of closing raise, calls this with the trigger.
export function onSheetClosed(trigger) {
  focusOn(trigger);
}

// Idempotent: a sheet that is not open is left alone and the focus is not moved a second time.
export function closeSheet(dialog) {
  if (!dialog.open) return;
  dialog.close();
  onSheetClosed(triggers.get(dialog));
}

// A backdrop click has the dialog as its target AND a point outside the dialog's box: the padding, the border,
// the gaps between the children and the end of a text-selection drag also hit-test as the dialog itself.
// With no usable point or box the sheet stays open; a click on anything inside never closes. It also stays open
// for the tail of the opening gesture (the 2nd click of a double click) and when the press began inside the box.
export function onBackdropClick(event, dialog, now = clock) {
  const pressedOutside = takePress(dialog);
  if (event.target !== dialog || isSettling(dialog, event, now)) return false;
  if (isOutside(dialog, event) !== true || pressedOutside === false) return false;
  closeSheet(dialog);
  return true;
}

// Anything but "blocked" is shown as "open": the line never claims a refusal it was not told about.
// The line holds the Hindi sentence in a span, then its English line (small.gloss) like every label.
// Built with createElement and textContent only: both sentences are text, never markup.
export function setResult(el, hindi, english, kind) {
  const doc = el.ownerDocument;
  const hindiNode = doc.createElement("span");
  hindiNode.textContent = hindi;
  const englishNode = doc.createElement("small");
  englishNode.setAttribute("class", "gloss");
  englishNode.setAttribute("lang", "en");
  englishNode.textContent = english;
  el.replaceChildren(hindiNode, englishNode);
  el.setAttribute("data-kind", kind === "blocked" ? "blocked" : "open");
}
