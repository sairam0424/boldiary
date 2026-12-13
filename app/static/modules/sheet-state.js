// The BP row's button opens a sheet under the rows. aria-expanded on that button tells a screen reader
// whether the sheet is open; it is written here, in one place, wherever the sheet opens or closes.
export const BP_OPENER_ID = "bp-fix-open";

// Says on the BP button (if the rows have one now) whether the sheet it opens is open. A page without
// the button, as when the card is down, is left alone.
export function setExpanded(doc, expanded) {
  doc
    .getElementById(BP_OPENER_ID)
    ?.setAttribute("aria-expanded", String(expanded));
}
