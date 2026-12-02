// The open-items line beside Save. The count is the rows that are amber on the screen right now: doubtful values
// and missing values that were expected. The grey empty danger-signs row is never counted (the app cannot know
// whether signs exist). A tap brings the first of them into view and puts the focus on its button, if it has one.
// The line says WHAT is open when one item is, and that item is the BP: the label of the BP row and then the words
// of that row ("not recorded", or the doubtful wording), all of them strings the page already has. Otherwise it
// says how many.
import { BP_FIX } from "./numeric-fix.js";

export const OPEN_ITEMS_ID = "open-items";
const ROW_PREFIX = "record-";
const BP_LABEL_KEY = "field.bp";
const BP_NOT_RECORDED_KEY = "field.none_said";
const BP_DOUBTFUL_KEY = "field.unsure_value";

// What the line reads. `rows` is what the open rows say of themselves: their key and the value they carry
// (empty when nothing was heard).
export function openItemsText(rows, t) {
  if (rows.length !== 1) return t("review.open_many", { n: rows.length });
  const [only] = rows;
  if (only.key !== BP_FIX.rowKey) return t("review.open_one");
  const said = only.value === "" ? t(BP_NOT_RECORDED_KEY) : t(BP_DOUBTFUL_KEY);
  return `${t(BP_LABEL_KEY)} ${said}`;
}

const plainScroll = (element, options) => element.scrollIntoView?.(options);
let remembered = null; // the words and the scroll of the last draw, for a draw that is only given the rows

const amberRows = () =>
  Array.from(document.getElementById("record-rows").children).filter(
    (row) => row.dataset.status === "amber",
  );

const factsOf = (row) => ({
  key: row.id.slice(ROW_PREFIX.length),
  value: row.dataset.value ?? "",
});

function jumpToFirstOpenItem() {
  const [first] = amberRows();
  if (!first) return;
  remembered.scrollInto(first, { block: "center" });
  const target = first.querySelector("button");
  if (target) target.focus({ preventScroll: true });
}

// `scrollInto(element, options)` is the page's own scroll, which keeps the room for the pinned bar.
export function syncOpenItems(t, scrollInto) {
  const button = document.getElementById(OPEN_ITEMS_ID);
  if (button && t)
    remembered = {
      t,
      scrollInto: scrollInto ?? remembered?.scrollInto ?? plainScroll,
    };
  if (!button || !remembered) return;
  if (!button.dataset.bound) {
    button.dataset.bound = "1";
    button.addEventListener("click", jumpToFirstOpenItem);
  }
  const open = amberRows();
  button.dataset.count = String(open.length);
  button.querySelector("span").textContent = openItemsText(
    open.map(factsOf),
    remembered.t,
  );
  button.hidden = open.length === 0;
}
