// R7-6: only the overdue date chip stays amber. ui.js tags it data-kind="overdue"; every other date chip keeps
// data-kind="due" (judge.css draws it calm), and the done and the danger chips are the chips they were.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { renderHouseholds } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);

const row = (id, dueDays) => ({ id, name_hi: `घर ${id}`, category: "antenatal", due_days: dueDays });

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

function draw(rows, doneIds = [], dangerIds = []) {
  renderHouseholds({
    rows,
    selectedId: null,
    doneIds: new Set(doneIds),
    dangerIds: new Set(dangerIds),
    t,
    onSelect: () => {},
  });
}
const card = (id) => doc.querySelectorAll("li").find((li) => li.dataset.id === id);
const chips = (id) => card(id).querySelectorAll(".chip").map((chip) => [chip.dataset.kind, chip.textContent]);

test("an overdue visit carries the overdue kind, however many days late it is", () => {
  draw([row("B01", -1), row("B02", -2), row("B03", -30)]);
  for (const id of ["B01", "B02", "B03"]) assert.deepEqual(chips(id), [["overdue", DICT["due.overdue"]]], id);
});

test("today, tomorrow, the day after and a day count are the calm due kind", () => {
  draw([row("B01", 0), row("B02", 1), row("B03", 2), row("B04", 3), row("B05", 40)]);
  assert.deepEqual(chips("B01"), [["due", DICT["due.today"]]]);
  assert.deepEqual(chips("B02"), [["due", DICT["due.tomorrow"]]]);
  assert.deepEqual(chips("B03"), [["due", DICT["due.day_after"]]]);
  assert.deepEqual(chips("B04"), [["due", t("due.in_days", { n: 3 })]]);
  assert.deepEqual(chips("B05"), [["due", t("due.in_days", { n: 40 })]]);
});

test("the overdue kind is the only amber one: exactly one kind name, not a second flag", () => {
  draw([row("B01", -2), row("B02", 0), row("B03", 5)]);
  const kinds = ["B01", "B02", "B03"].flatMap((id) => chips(id).map(([kind]) => kind));
  assert.deepEqual(kinds, ["overdue", "due", "due"]);
});

test("the done chip and the danger chip are the chips they were, overdue or not", () => {
  draw([row("B01", -2), row("B02", 0), row("B03", null)], ["B01", "B02", "B03"], ["B01"]);
  assert.deepEqual(chips("B01"), [
    ["done", DICT["household.done"]],
    ["danger", DICT["chip.danger"]],
  ]);
  assert.deepEqual(chips("B02"), [["done", DICT["household.done"]]]);
  assert.deepEqual(chips("B03"), [["done", DICT["household.done"]]]);
});

test("a card with no due date still has no chip", () => {
  draw([row("B01", null), row("B02", undefined)]);
  assert.deepEqual(chips("B01"), []);
  assert.deepEqual(chips("B02"), []);
});
