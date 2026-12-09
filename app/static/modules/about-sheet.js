// The About sheet is a native <dialog>: the browser already handles Esc, the focus trap and the dimmed backdrop.
// These helpers add the rest: where the focus goes on open and on close, a click on the backdrop, and the
// result line. Pure: the dialog, the trigger and the line are handed in, and nothing runs at import time.
export const TITLE_ID = "about-title";
const triggers = new WeakMap();

function focusOn(element) {
  if (element && typeof element.focus === "function") element.focus();
}

// Show the sheet as a modal (once), remember what opened it, and put the focus on the heading (tabindex -1).
export function openSheet(dialog, trigger) {
  if (!dialog.open) dialog.showModal();
  if (trigger) triggers.set(dialog, trigger);
  focusOn(dialog.querySelector(`#${TITLE_ID}`));
}

// The `close` event of the dialog, which Esc and every other way of closing raise, calls this with the trigger.
export function onSheetClosed(trigger) {
  focusOn(trigger);
}

export function closeSheet(dialog) {
  if (dialog.open) dialog.close();
  onSheetClosed(triggers.get(dialog));
}

// A click whose target is the dialog itself is a click on the backdrop; a click on anything inside never closes.
export function onBackdropClick(event, dialog) {
  if (event.target !== dialog) return false;
  closeSheet(dialog);
  return true;
}

// Anything but "blocked" is shown as "open": the line never claims a refusal it was not told about.
export function setResult(el, text, kind) {
  el.textContent = text;
  el.setAttribute("data-kind", kind === "blocked" ? "blocked" : "open");
}
