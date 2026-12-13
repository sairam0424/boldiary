// The saved records live in a dropdown in the header (opened and closed by header-menus.js): a button with the count,
// and a panel that holds the list drawn by ui.renderSaved. This module keeps the count and the outline on the button.
import { flashOnce } from "./flash.js";

const part = (doc, id) => doc.getElementById(id);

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
