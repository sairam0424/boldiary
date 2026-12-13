// "आज के घर" is one slim control that opens the six household cards on demand. It is a disclosure (a button with
// aria-expanded inside the heading, the cards in the panel it controls). The household that is picked shows by name
// on the control, so she sees who the visit is for without opening the list, and a tap on a card shuts the list
// and puts the focus on the control (the card she pressed is no longer drawn, so the focus must not be lost).
import { closeOnEscape, createDisclosure } from "./disclosure.js";

const part = (doc, id) => doc.getElementById(id);

export function bindHouseholdToggle(doc = document) {
  const section = part(doc, "household-list");
  const button = part(doc, "household-toggle");
  const panel = part(doc, "household-panel");
  if (!section || !button || !panel) return null;
  const disclosure = createDisclosure({ button, panel });
  button.addEventListener("click", () => disclosure.toggle());
  closeOnEscape(section, disclosure);
  return {
    disclosure,
    // After a card was pressed (picked or put down): the list shuts and the focus is on the control.
    afterPick() {
      disclosure.close({ focus: true });
    },
  };
}

// The control's two read-outs: how many households there are, and (when one is picked) which.
export function showHouseholdSummary({ count, chosenName }, doc = document) {
  const total = part(doc, "household-count");
  const chosen = part(doc, "household-chosen");
  if (total) total.textContent = String(count);
  if (!chosen) return;
  chosen.textContent = chosenName ?? "";
  chosen.hidden = !chosenName;
}
