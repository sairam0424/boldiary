// A pair of numbers joined by a slash and spaces ("150 / 100") is never split across lines: the page holds it
// in one run that does not wrap, and the words of the text stay the words they were. A pair with no space
// ("150/100") has no place to break and is left as it is.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { numberRuns } from "../../app/static/modules/keep-together.js";
import { renderDanger, renderRecord, renderSaved } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = (key) => HINDI[key] ?? key;

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});
const el = (id) => doc.getElementById(id);

// ---- R2-8: a pair of numbers is never split ----

test("numberRuns marks each pair of numbers joined by a slash and spaces and leaves the words around it", () => {
  assert.deepEqual(numberRuns("बीपी 150 / 100 है"), [
    { text: "बीपी ", whole: false },
    { text: "150 / 100", whole: true },
    { text: " है", whole: false },
  ]);
  assert.deepEqual(numberRuns("150 / 100"), [{ text: "150 / 100", whole: true }]);
  assert.deepEqual(numberRuns("120 /80 और 150/ 100"), [
    { text: "120 /80", whole: true },
    { text: " और ", whole: false },
    { text: "150/ 100", whole: true },
  ]);
});

test("a pair with no space has no place to break, so it is left in its text", () => {
  assert.deepEqual(numberRuns("150/100"), [{ text: "150/100", whole: false }]);
  assert.deepEqual(numberRuns("बीपी 150/100 है"), [{ text: "बीपी 150/100 है", whole: false }]);
});

test("numberRuns gives a text with no pair back whole, and an empty text as nothing to draw", () => {
  assert.deepEqual(numberRuns("तेज़ सिर दर्द"), [{ text: "तेज़ सिर दर्द", whole: false }]);
  assert.deepEqual(numberRuns("वज़न 62 किलो"), [{ text: "वज़न 62 किलो", whole: false }]);
  assert.deepEqual(numberRuns(""), []);
});

test("numberRuns keeps every character: the runs joined are the text", () => {
  for (const text of ["बीपी 150 / 100 है", "150/100", "a 1/2 b 3 / 4 c", "/", "5/", "/5", "5 /", "१५०/१००"])
    assert.equal(numberRuns(text).map((run) => run.text).join(""), text);
});

const wholeRuns = (node) => node.children.filter((child) => child.classList.contains("nobr"));

test("a chip with a pair of numbers keeps its words and holds the pair in one run", () => {
  renderDanger([{ code: "ANC_HIGH_BP", level: "check", source_quote: "बीपी 150 / 100 है" }], t);
  const chip = el("danger-chips").children[0];
  assert.equal(chip.textContent, "बीपी 150 / 100 है");
  assert.deepEqual(wholeRuns(chip).map((run) => run.textContent), ["150 / 100"]);
});

test("a chip with no pair of numbers is still one text node", () => {
  renderDanger([{ code: "ANC_HEADACHE_VISION", level: "red", source_quote: "तेज़ सिरदर्द" }], t);
  const chip = el("danger-chips").children[0];
  assert.equal(chip.textContent, "तेज़ सिरदर्द");
  assert.equal(chip.children.length, 0);
});

test("a BP row keeps its value as it is and holds the heard words with spaces in one run", () => {
  renderRecord({
    rows: [
      {
        key: "bp",
        labelKey: "field.bp",
        status: "ok",
        valueText: "150/100",
        valueKey: null,
        quote: "150 / 100",
        sourceKey: "src.correction",
        dataValue: "150/100",
      },
    ],
    readbackText: "",
    t,
    onFixNumber: () => {},
  });
  const row = el("record-bp");
  const [value] = row.querySelectorAll("dd");
  assert.equal(value.textContent, "150/100");
  assert.equal(value.children.length, 0, "a value with no space in it has nowhere to break");
  const quote = row.querySelector(".quote");
  assert.equal(quote.textContent, `${HINDI["field.said"]}: 150 / 100`);
  assert.deepEqual(wholeRuns(quote).map((run) => run.textContent), ["150 / 100"]);
});

test("a saved row keeps its BP as it is and holds a quote with a pair of numbers in one run", () => {
  renderSaved({
    visits: [
      {
        id: "v1",
        beneficiary_id: "B03",
        beneficiary_name: "लक्ष्मी देवी",
        visit_date: "2026-12-01",
        created_at: "2026-12-01T11:42:00+05:30",
        corrections: 1,
        confirmed_via: "button",
        record: { bp: { value: { sys: 150, dia: 100 } } },
        danger: [{ source_quote: "बीपी 150 / 100 है" }],
      },
    ],
    todayIso: "2026-12-01",
    t,
  });
  const item = el("saved-list").querySelector("ul").children[0];
  const metas = item.querySelectorAll(".meta");
  const bp = metas.find((meta) => meta.textContent.includes("150/100"));
  assert.equal(bp.textContent, `${HINDI["field.bp"]} 150/100`);
  assert.equal(bp.children.length, 0, "the BP of a saved row has nowhere to break");
  const quote = item.querySelector(".saved-quote");
  assert.equal(quote.textContent, "बीपी 150 / 100 है");
  assert.deepEqual(wholeRuns(quote).map((run) => run.textContent), ["150 / 100"]);
});
