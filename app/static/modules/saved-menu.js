// The saved records live in a dropdown in the header: a button with the count, and a panel that holds the list.
// It is a disclosure, not a menu: the button keeps the focus when it opens, Tab reaches the panel (so a long list
// can be scrolled by keyboard), Escape closes it and returns to the button, and so does a click or the focus
// going anywhere outside it. The list itself is drawn by ui.renderSaved; this module only opens, closes and counts.
import { closeOnEscape, createDisclosure } from "./disclosure.js";
import { flashOnce } from "./flash.js";

const part = (doc, id) => doc.getElementById(id);

export function bindSavedMenu(doc = document) {
  const menu = part(doc, "saved-menu");
  const button = part(doc, "saved-toggle");
  const panel = part(doc, "saved-panel");
  if (!menu || !button || !panel) return null;
  const disclosure = createDisclosure({ button, panel });
  button.addEventListener("click", () => disclosure.toggle());
  closeOnEscape(menu, disclosure);
  const leaves = (event) => disclosure.isOpen() && !menu.contains(event.target);
  doc.addEventListener("click", (event) => {
    if (leaves(event)) disclosure.close();
  });
  doc.addEventListener("focusin", (event) => {
    if (leaves(event)) disclosure.close();
  });
  return disclosure;
}

// The badge on the button follows the list. A zero is written too ("0" is an answer), and the style sheet reads
// data-count to draw an empty list quietly.
export function setSavedCount(count, doc = document) {
  const badge = part(doc, "saved-count");
  const button = part(doc, "saved-toggle");
  if (badge) badge.textContent = String(count);
  if (button) button.dataset.count = String(count);
}

// After a save the page says where the visit went: the button outlines once (the panel may be shut, so the card
// itself is not what she looks at). The household chip and the card are flashed by saved-flash.js as before.
export function flashSavedButton(doc = document, setTimeoutImpl = setTimeout) {
  flashOnce(part(doc, "saved-toggle"), setTimeoutImpl);
}
