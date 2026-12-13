// The two lists the first screen does not carry, the households of the day and the saved records, are dropdowns in the
// header: each a real button with a count (aria-expanded, aria-controls) and the panel it opens. They are
// disclosures, not menus: the focus stays on the button when one opens, Tab reaches the panel (so a long list can be
// scrolled by keyboard), only one is open at a time, and Escape, a click elsewhere or the focus leaving closes
// it (Escape puts the focus back on the button). The lists themselves are drawn by ui.js; this module only opens and
// closes.
import { closeOnEscape, createDisclosure } from "./disclosure.js";

const MENUS = Object.freeze([
  { key: "household", menu: "household-menu", button: "household-toggle", panel: "household-panel" },
  { key: "saved", menu: "saved-menu", button: "saved-toggle", panel: "saved-panel" },
]);

export function bindHeaderMenus(doc = document) {
  const found = MENUS.map((spec) => ({
    spec,
    menu: doc.getElementById(spec.menu),
    button: doc.getElementById(spec.button),
    panel: doc.getElementById(spec.panel),
  })).filter((part) => part.menu && part.button && part.panel);
  const opened = {};
  const closeOthers = (key) => {
    for (const other of found) if (other.spec.key !== key) opened[other.spec.key]?.close();
  };
  for (const { spec, menu, button, panel } of found) {
    const disclosure = createDisclosure({
      button,
      panel,
      onChange: (open) => open && closeOthers(spec.key),
    });
    opened[spec.key] = disclosure;
    button.addEventListener("click", () => disclosure.toggle());
    closeOnEscape(menu, disclosure);
  }
  const leaves = (menu, key, event) => opened[key].isOpen() && !menu.contains(event.target);
  doc.addEventListener("click", (event) => {
    for (const { spec, menu } of found) if (leaves(menu, spec.key, event)) opened[spec.key].close();
  });
  doc.addEventListener("focusin", (event) => {
    for (const { spec, menu } of found) if (leaves(menu, spec.key, event)) opened[spec.key].close();
  });
  return opened;
}
