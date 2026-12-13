// After a save the visit she made is shown where she is looking: the "done" chip of its household and the card of
// the visit itself, in the list of saved records, are outlined once. The chip is brought into view, and the
// confirmation under the list too, when both fit in the window together (the chip comes first when they do not).
// Then the page is moved a little more, only as far as needed, so that the first lines of the card are in the
// window as well without the chip leaving it: the save is seen to have closed the loop.
import { flashOnce } from "./flash.js";

const EDGE_PX = 8; // what is kept clear above and below what is shown
const FIRST_LINES_PX = 96; // how much of the card counts as its first lines

const fitsTogether = (first, second, windowHeight) => {
  const top = first.getBoundingClientRect?.().top;
  const bottom = second.getBoundingClientRect?.().bottom;
  return (
    Number.isFinite(top) &&
    Number.isFinite(bottom) &&
    bottom - top <= windowHeight
  );
};

// How far the page has to move down (up is negative) for the whole chip and the first lines of the card to be
// inside the window: 0 when they are, null when they cannot both be. Pure: the two are `{ top, bottom }` as the
// window sees them now; `chip` may be null (the household has no done chip).
export function scrollNeeded({ chip, card, windowHeight }) {
  const cardEnd = card.top + Math.min(card.bottom - card.top, FIRST_LINES_PX);
  const parts = [{ top: card.top, bottom: cardEnd }, ...(chip ? [chip] : [])];
  const fewest =
    Math.max(...parts.map((part) => part.bottom)) - (windowHeight - EDGE_PX);
  const most = Math.min(...parts.map((part) => part.top)) - EDGE_PX;
  return fewest <= most ? Math.min(Math.max(0, fewest), most) : null;
}

const savedCard = (doc, visitId) => {
  const cards = Array.from(
    doc.querySelectorAll('#saved-list [data-testid="saved-item"]'),
  );
  return visitId === undefined
    ? cards[0]
    : cards.find((card) => card.dataset.id === String(visitId));
};

function showCardWithChip(chip, card) {
  const chipBox = chip?.getBoundingClientRect?.();
  const cardBox = card?.getBoundingClientRect?.();
  if (
    !cardBox ||
    !Number.isFinite(cardBox.top) ||
    !(cardBox.bottom > cardBox.top) || // a card in the shut dropdown has no box: there is nothing to scroll to
    (chip && !Number.isFinite(chipBox?.top))
  )
    return;
  const by = scrollNeeded({
    chip: chip ? chipBox : null,
    card: cardBox,
    windowHeight: globalThis.innerHeight,
  });
  if (by) globalThis.scrollBy?.(0, by);
}

export function flashSavedVisit({
  householdId,
  visitId,
  doc = document,
  setTimeoutImpl = setTimeout,
}) {
  const house = Array.from(doc.querySelectorAll("#household-list li")).find(
    (item) => item.dataset.id === householdId,
  );
  const done = Array.from(house?.querySelectorAll(".chip") ?? []).find(
    (chip) => chip.dataset.kind === "done",
  );
  const card = savedCard(doc, visitId);
  const target = done ?? card;
  if (!target) return;
  for (const part of new Set([target, card])) flashOnce(part, setTimeoutImpl);
  target.scrollIntoView?.({ block: "nearest" });
  const toast = doc.getElementById("toast");
  if (
    toast &&
    !toast.hidden &&
    fitsTogether(target, toast, globalThis.innerHeight)
  )
    toast.scrollIntoView?.({ block: "nearest" });
  showCardWithChip(done, card);
}
