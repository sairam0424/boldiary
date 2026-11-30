// The household cards: a woman whose visit is saved today shows only the "done" chip. The due chip would
// say "today" next to "today's visit is done", which contradicts itself.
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

const row = (id, name, dueDays) => ({ id, name_hi: name, category: "antenatal", due_days: dueDays });
const LAXMI = row("B03", "लक्ष्मी देवी", 0);
const SUNITA = row("B07", "सुनीता देवी", 1);
const OVERDUE = row("B09", "गीता देवी", -2);
const UNDATED = row("B11", "मीना देवी", null);

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

function draw(rows, doneIds, selectedId = null) {
  renderHouseholds({ rows, selectedId, doneIds: new Set(doneIds), t, onSelect: () => {} });
}
const card = (id) => doc.querySelectorAll("li").find((li) => li.dataset.id === id);
const chips = (id) => card(id).querySelectorAll(".chip").map((chip) => [chip.dataset.kind, chip.textContent]);

test("a visit saved today shows only the done chip, not the due chip beside it", () => {
  draw([LAXMI, SUNITA], ["B03"]);
  assert.deepEqual(chips("B03"), [["done", DICT["household.done"]]]);
});

test("a card that is due and not done still shows its due chip and no done chip", () => {
  draw([LAXMI, SUNITA], ["B03"]);
  assert.deepEqual(chips("B07"), [["due", DICT["due.tomorrow"]]]);
});

test("the done chip wins over an overdue chip too, and a card with no due date still shows done", () => {
  draw([OVERDUE, UNDATED], ["B09", "B11"]);
  assert.deepEqual(chips("B09"), [["done", DICT["household.done"]]]);
  assert.deepEqual(chips("B11"), [["done", DICT["household.done"]]]);
});

test("a card that is not due and not done has no chip", () => {
  draw([UNDATED], []);
  assert.deepEqual(chips("B11"), []);
});

test("the card keeps its button, its pressed state and its data-id", () => {
  draw([LAXMI, SUNITA], ["B03"], "B03");
  const button = card("B03").querySelector("button");
  assert.ok(button, "li[data-id] > button");
  assert.equal(button.getAttribute("aria-pressed"), "true");
  assert.equal(card("B07").querySelector("button").getAttribute("aria-pressed"), "false");
  assert.equal(button.querySelector("span").textContent, "लक्ष्मी देवी");
});
