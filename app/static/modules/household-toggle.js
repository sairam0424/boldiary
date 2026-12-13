// "आज के घर" is a dropdown button in the header (opened and closed by header-menus.js) with the household cards in its
// panel. The household that is picked shows by name on the button, so she sees who the visit is for without opening
// the list; a tap on a card shuts the list and the focus goes back to the button (see app.js).
const part = (doc, id) => doc.getElementById(id);

// The button's two read-outs: how many households there are, and (when one is picked) which.
export function showHouseholdSummary({ count, chosenName }, doc = document) {
  const total = part(doc, "household-count");
  const chosen = part(doc, "household-chosen");
  if (total) total.textContent = String(count);
  if (!chosen) return;
  chosen.textContent = chosenName ?? "";
  chosen.hidden = !chosenName;
}
