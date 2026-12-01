// After a save the visit is shown: the household's done chip, or else the newest saved row, is outlined once
// and brought into view, and the confirmation under the list too when both fit in the window together.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { FLASH_MS, flashOnce } from "../../app/static/modules/flash.js";
import { flashSavedVisit } from "../../app/static/modules/saved-flash.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");

let doc;
let timers;
const clock = (callback, ms) => timers.push({ callback, ms });
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
  timers = [];
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.innerHeight;
});

function household(id, { done }) {
  const item = doc.createElement("li");
  item.setAttribute("data-id", id);
  const button = doc.createElement("button");
  const chip = doc.createElement("span");
  chip.classList.add("chip");
  chip.setAttribute("data-kind", done ? "done" : "due");
  button.append(chip);
  item.append(button);
  doc.getElementById("household-list").querySelector("ul").append(item);
  return chip;
}
const scrolls = (element) => {
  const asked = [];
  element.scrollIntoView = (options) => asked.push(options);
  return asked;
};

test("one outline comes and goes after 1.6 seconds", () => {
  const chip = household("B03", { done: true });
  flashOnce(chip, clock);
  assert.equal(chip.classList.contains("flash"), true);
  assert.equal(timers.at(-1).ms, FLASH_MS);
  timers.at(-1).callback();
  assert.equal(chip.classList.contains("flash"), false);
  assert.doesNotThrow(() => flashOnce(null, clock));
});

test("the done chip of the household is outlined and brought into view, no other", () => {
  const other = household("B07", { done: true });
  const chip = household("B03", { done: true });
  const asked = scrolls(chip);
  flashSavedVisit({ householdId: "B03", setTimeoutImpl: clock });
  assert.equal(chip.classList.contains("flash"), true);
  assert.equal(other.classList.contains("flash"), false);
  assert.deepEqual(asked, [{ block: "nearest" }]);
});

test("with no done chip for it, the newest saved row is shown instead", () => {
  household("B03", { done: false });
  const row = doc.createElement("li");
  row.setAttribute("data-testid", "saved-item");
  doc.getElementById("saved-list").querySelector("ul").append(row);
  const asked = scrolls(row);
  flashSavedVisit({ householdId: "B03", setTimeoutImpl: clock });
  assert.equal(row.classList.contains("flash"), true);
  assert.deepEqual(asked, [{ block: "nearest" }]);
});

test("with nothing to show, nothing happens", () => {
  assert.doesNotThrow(() => flashSavedVisit({ householdId: undefined, setTimeoutImpl: clock }));
  assert.equal(timers.length, 0);
});

test("the confirmation is brought into view too when it fits in the window with the chip, and not when it does not", () => {
  globalThis.innerHeight = 568;
  const chip = household("B03", { done: true });
  const toast = doc.getElementById("toast");
  toast.hidden = false;
  const toastScrolls = scrolls(toast);
  scrolls(chip);
  chip.getBoundingClientRect = () => ({ top: 338, bottom: 390 });
  toast.getBoundingClientRect = () => ({ top: 513, bottom: 807 });
  flashSavedVisit({ householdId: "B03", setTimeoutImpl: clock });
  assert.equal(toastScrolls.length, 1, "chip at 338 and toast to 807: 469 px fit in 568");
  toastScrolls.length = 0;
  chip.getBoundingClientRect = () => ({ top: 10, bottom: 60 });
  toast.getBoundingClientRect = () => ({ top: 700, bottom: 760 });
  flashSavedVisit({ householdId: "B03", setTimeoutImpl: clock });
  assert.equal(toastScrolls.length, 0, "chip at 10 and toast to 760: 750 px do not fit in 568");
});
