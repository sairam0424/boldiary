// Each chip in the danger banner says whether it is a red sign or a rule-based check, in an attribute the style
// sheet can draw differently. The chip's text stays the heard words: nothing is added inside the li, except that the
// check chip of the blood pressure starts with the word of the BP row's label ("बीपी 150 / 100", R4-6).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { renderDanger } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);
const flag = (code, level, quote) => ({ code, level, source_quote: quote, sources: ["lexicon"] });

const HEADACHE = flag("ANC_SEVERE_HEADACHE", "red", "तेज सिर दर्द");
const BP = flag("ANC_HIGH_BP", "check", "150 / 100");
const BP_CHIP = `${DICT["field.bp"]} ${BP.source_quote}`;

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const chips = () => doc.getElementById("danger-chips").children;
const seen = () => chips().map((li) => [li.textContent, li.getAttribute("data-level")]);

test("a red sign and a check each carry their own level", () => {
  renderDanger([HEADACHE, BP], t);
  assert.deepEqual(seen(), [
    ["तेज सिर दर्द", "red"],
    [BP_CHIP, "check"],
  ]);
});

test("the level goes with its chip when the check was listed first", () => {
  renderDanger([BP, HEADACHE], t);
  assert.deepEqual(seen(), [
    ["तेज सिर दर्द", "red"],
    [BP_CHIP, "check"],
  ]);
});

test("a check-only banner marks every chip as a check", () => {
  renderDanger([BP, flag("ANC_FEVER", "check", "बुखार था")], t);
  assert.deepEqual(
    seen().map(([, level]) => level),
    ["check", "check"],
  );
});

test("the text of a chip is the quote; the BP check chip has its label in front and nothing else is added inside it", () => {
  renderDanger([HEADACHE, BP], t);
  const [plain, withPair] = chips();
  assert.equal(plain.children.length, 0, "a chip holds only its text");
  assert.equal(plain.childNodes.length, 1);
  assert.equal(plain.textContent, HEADACHE.source_quote);
  // a pair of numbers with a space beside its slash is held in one run that does not wrap (R2-8); the run
  // is the quote's own words, and the label of the BP row before it is the only thing added to the chip
  assert.equal(withPair.textContent, BP_CHIP);
  assert.deepEqual(
    withPair.children.map((run) => [run.localName, run.classList.contains("nobr"), run.textContent]),
    [["span", true, BP.source_quote]],
  );
  assert.equal(withPair.childNodes.length, 2);
});

test("the label of the BP is put before the numbers only on the BP check chip, only once, and only before digits", () => {
  const words = (flags) => (renderDanger(flags, t), seen().map(([text]) => text));
  assert.deepEqual(words([flag("ANC_HIGH_BP", "check", "बीपी 150 / 100 है")]), ["बीपी 150 / 100 है"]);
  assert.deepEqual(words([flag("ANC_HIGH_BP", "check", "BP 150/100")]), ["BP 150/100"]);
  assert.deepEqual(words([flag("ANC_HIGH_BP", "check", "एक सौ पचास बटा सौ")]), ["एक सौ पचास बटा सौ"]);
  assert.deepEqual(words([flag("ANC_FEVER", "check", "104 बुखार")]), ["104 बुखार"], "another check keeps the words as heard");
  assert.deepEqual(words([flag("ANC_HIGH_BP", "red", "150 / 100")]), ["150 / 100"], "a red sign is never touched");
});

test("a level that is neither red nor check is written as it is, and one without a level gets no attribute", () => {
  renderDanger([flag("X1", "amber", "पहला"), { code: "X2", source_quote: "दूसरा" }], t);
  assert.deepEqual(seen(), [
    ["पहला", "amber"],
    ["दूसरा", null],
  ]);
});

test("a new banner replaces the chips, levels and all", () => {
  renderDanger([HEADACHE, BP], t);
  renderDanger([BP], t);
  assert.deepEqual(seen(), [[BP_CHIP, "check"]]);
  renderDanger([], t);
  assert.equal(chips().length, 0);
});

test("the banner itself is untouched: its level, text and visibility", () => {
  renderDanger([HEADACHE, BP], t);
  const banner = doc.getElementById("danger-banner");
  assert.equal(banner.hidden, false);
  assert.equal(banner.dataset.level, "red");
  assert.equal(banner.querySelector("strong").textContent, DICT["danger.title"]);
  assert.equal(banner.getAttribute("aria-label"), DICT["danger.label"]);
});
