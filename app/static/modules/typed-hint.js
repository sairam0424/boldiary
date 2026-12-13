// The hint under the typed box's label. A send with nothing written leaves it on the page (the toast goes
// after a few seconds), marks the box as the one at fault, ties the hint to it for a screen reader and puts
// the cursor in it. Typing, or a send with words, takes all of it down. The words are those of the toast
// (typed.empty, set by the page's own data-i18n); nothing is said here.
const BOX_ID = "typed-input";
const HINT_ID = "typed-hint";

export function showTypedHint() {
  const hint = document.getElementById(HINT_ID);
  const box = document.getElementById(BOX_ID);
  if (!hint || !box) return;
  hint.hidden = false;
  box.setAttribute("aria-invalid", "true");
  box.setAttribute("aria-describedby", HINT_ID);
  box.focus();
}

export function clearTypedHint() {
  const hint = document.getElementById(HINT_ID);
  const box = document.getElementById(BOX_ID);
  if (hint) hint.hidden = true;
  if (!box) return;
  box.removeAttribute("aria-invalid");
  box.removeAttribute("aria-describedby");
}
