// Each chip in the danger banner says whether it is a red sign or a rule-based check, in an attribute the style
// sheet can draw differently. The chip's text stays the heard words: nothing is added inside the li.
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
    ["150 / 100", "check"],
  ]);
});

test("the level goes with its chip when the check was listed first", () => {
  renderDanger([BP, HEADACHE], t);
  assert.deepEqual(seen(), [
    ["तेज सिर दर्द", "red"],
    ["150 / 100", "check"],
  ]);
});

test("a check-only banner marks every chip as a check", () => {
  renderDanger([BP, flag("ANC_FEVER", "check", "बुखार था")], t);
  assert.deepEqual(
    seen().map(([, level]) => level),
    ["check", "check"],
  );
});

test("the text of a chip is the quote and nothing is added inside it", () => {
  renderDanger([HEADACHE, BP], t);
  const [plain, withPair] = chips();
  assert.equal(plain.children.length, 0, "a chip holds only its text");
  assert.equal(plain.childNodes.length, 1);
  assert.equal(plain.textContent, HEADACHE.source_quote);
  // a pair of numbers with a space beside its slash is held in one run that does not wrap (R2-8); the run
  // is the quote's own words, and nothing else is inside the chip
  assert.equal(withPair.textContent, BP.source_quote);
  assert.deepEqual(
    withPair.children.map((run) => [run.localName, run.classList.contains("nobr"), run.textContent]),
    [["span", true, BP.source_quote]],
  );
  assert.equal(withPair.childNodes.length, 1);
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
  assert.deepEqual(seen(), [["150 / 100", "check"]]);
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
