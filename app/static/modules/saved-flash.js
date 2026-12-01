// After a save the visit she made is shown where she is looking: the "done" chip of its household, or else
// the newest saved row, is brought into view and outlined once. The confirmation under the list is brought
// into view too, when both fit in the window together (the chip comes first when they do not).
import { flashOnce } from "./flash.js";

const fitsTogether = (first, second, windowHeight) => {
  const top = first.getBoundingClientRect?.().top;
  const bottom = second.getBoundingClientRect?.().bottom;
  return Number.isFinite(top) && Number.isFinite(bottom) && bottom - top <= windowHeight;
};

export function flashSavedVisit({ householdId, doc = document, setTimeoutImpl = setTimeout }) {
  const house = Array.from(doc.querySelectorAll("#household-list li")).find(
    (item) => item.dataset.id === householdId,
  );
  const done = Array.from(house?.querySelectorAll(".chip") ?? []).find(
    (chip) => chip.dataset.kind === "done",
  );
  const target = done ?? doc.querySelector('#saved-list [data-testid="saved-item"]');
  if (!target) return;
  flashOnce(target, setTimeoutImpl);
  target.scrollIntoView?.({ block: "nearest" });
  const toast = doc.getElementById("toast");
  if (toast && !toast.hidden && fitsTogether(target, toast, globalThis.innerHeight))
    toast.scrollIntoView?.({ block: "nearest" });
}
