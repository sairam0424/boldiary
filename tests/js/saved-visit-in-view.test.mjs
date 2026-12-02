// A save closes the loop on the screen: the done chip of the household and the first lines of the card of the
// visit just saved are both inside the window, and both are outlined once. The scroll is worked out from where the
// two stand (scrollNeeded is pure); the page is moved only as far as needed, never so far that the chip leaves.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { flashSavedVisit, scrollNeeded } from "../../app/static/modules/saved-flash.js";
import { renderSaved } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = (key) => HINDI[key] ?? key;

const box = (top, height) => ({ top, bottom: top + height });
const WINDOW = 720;

// ---- the arithmetic ----

test("both already in the window: no scroll", () => {
  assert.equal(scrollNeeded({ chip: box(300, 28), card: box(500, 60), windowHeight: WINDOW }), 0);
});

test("the first lines of the card are below the window: scroll down just enough, the chip stays in", () => {
  const by = scrollNeeded({ chip: box(428, 28), card: box(705, 90), windowHeight: WINDOW });
  assert.equal(by, 705 + 90 - (WINDOW - 8), "the card's first 90 px end 8 px above the bottom of the window");
  assert.ok(428 - by >= 8, "the chip is still in the window");
});

test("only the first lines of a tall card have to show, not the whole of it", () => {
  const short = scrollNeeded({ chip: box(300, 28), card: box(705, 90), windowHeight: WINDOW });
  const tall = scrollNeeded({ chip: box(300, 28), card: box(705, 400), windowHeight: WINDOW });
  assert.equal(tall, 705 + 96 - (WINDOW - 8));
  assert.ok(tall >= short);
});

test("the chip is above the window: scroll up to it, the card is below and still not in reach", () => {
  assert.equal(scrollNeeded({ chip: box(-40, 28), card: box(300, 60), windowHeight: WINDOW }), -48);
});

test("the two cannot be in the window together: no scroll is asked for (the chip keeps its place)", () => {
  assert.equal(scrollNeeded({ chip: box(60, 28), card: box(1100, 60), windowHeight: WINDOW }), null);
});

test("with no chip the card alone decides", () => {
  assert.equal(scrollNeeded({ chip: null, card: box(705, 60), windowHeight: WINDOW }), 705 + 60 - (WINDOW - 8));
  assert.equal(scrollNeeded({ chip: null, card: box(300, 60), windowHeight: WINDOW }), 0);
});

// ---- on the page ----

let doc;
let timers;
let scrolled;
const clock = (callback, ms) => timers.push({ callback, ms });
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
  globalThis.innerHeight = WINDOW;
  scrolled = [];
  globalThis.scrollBy = (x, y) => scrolled.push([x, y]);
  timers = [];
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.innerHeight;
  delete globalThis.scrollBy;
});

function household(id, { done, top = 400 }) {
  const item = doc.createElement("li");
  item.setAttribute("data-id", id);
  const button = doc.createElement("button");
  const chip = doc.createElement("span");
  chip.classList.add("chip");
  chip.setAttribute("data-kind", done ? "done" : "due");
  chip.getBoundingClientRect = () => box(top, 28);
  button.append(chip);
  item.append(button);
  doc.getElementById("household-list").querySelector("ul").append(item);
  return chip;
}

const visit = (id, name) => ({
  id,
  beneficiary_id: "B03",
  beneficiary_name: name,
  visit_date: "2026-12-02",
  created_at: "2026-12-02T10:00:00+05:30",
  record: { bp: null },
  danger: [],
  confirmed_via: "button",
  corrections: 0,
});

function savedCards(tops) {
  renderSaved({ visits: tops.map((_, index) => visit(`v${index}`, `नाम ${index}`)), todayIso: "2026-12-02", t });
  const cards = doc.querySelectorAll('#saved-list [data-testid="saved-item"]');
  cards.forEach((card, index) => {
    card.getBoundingClientRect = () => box(tops[index], 60);
  });
  return cards;
}

test("each saved row carries the id of its visit, so the card of the visit just saved can be found", () => {
  const cards = savedCards([705, 780]);
  assert.deepEqual(
    cards.map((card) => card.dataset.id),
    ["v0", "v1"],
  );
});

test("the card of the visit that was saved is outlined, not the first one when it is another", () => {
  household("B03", { done: true });
  const cards = savedCards([705, 780]);
  flashSavedVisit({ householdId: "B03", visitId: "v1", setTimeoutImpl: clock });
  assert.equal(cards[1].classList.contains("flash"), true);
  assert.equal(cards[0].classList.contains("flash"), false);
});

test("the chip and the card are both outlined once, with the ring taken down together after 1.6 seconds", () => {
  const chip = household("B03", { done: true });
  const [card] = savedCards([705]);
  flashSavedVisit({ householdId: "B03", visitId: "v0", setTimeoutImpl: clock });
  assert.equal(chip.classList.contains("flash"), true);
  assert.equal(card.classList.contains("flash"), true);
  for (const timer of timers) timer.callback();
  assert.equal(chip.classList.contains("flash"), false);
  assert.equal(card.classList.contains("flash"), false);
});

test("a card that is below the window is scrolled up to, by the amount that keeps the chip in", () => {
  household("B03", { done: true, top: 428 });
  savedCards([705]);
  flashSavedVisit({ householdId: "B03", visitId: "v0", setTimeoutImpl: clock });
  assert.deepEqual(scrolled, [[0, 705 + 60 - (WINDOW - 8)]]);
});

test("nothing is scrolled when the chip and the card are already in view", () => {
  household("B03", { done: true, top: 200 });
  savedCards([500]);
  flashSavedVisit({ householdId: "B03", visitId: "v0", setTimeoutImpl: clock });
  assert.deepEqual(scrolled, []);
});

test("when both cannot be in the window the page is left with the chip (as it always was)", () => {
  household("B03", { done: true, top: 60 });
  savedCards([1400]);
  flashSavedVisit({ householdId: "B03", visitId: "v0", setTimeoutImpl: clock });
  assert.deepEqual(scrolled, []);
});

test("a visit id that is not in the list outlines no card: the list may not be drawn again yet", () => {
  household("B03", { done: true });
  const cards = savedCards([705]);
  flashSavedVisit({ householdId: "B03", visitId: "gone", setTimeoutImpl: clock });
  assert.equal(cards[0].classList.contains("flash"), false);
});

test("a page that cannot scroll is left alone", () => {
  household("B03", { done: true, top: 428 });
  savedCards([705]);
  delete globalThis.scrollBy;
  assert.doesNotThrow(() => flashSavedVisit({ householdId: "B03", visitId: "v0", setTimeoutImpl: clock }));
});
