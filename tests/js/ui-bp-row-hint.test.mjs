// The BP row that has no number says "not recorded" (it was "not stated", which blames the speaker for a
// recogniser miss) and carries a hint that points to the button beside it. The danger row shares the words
// of the empty value and must never come to mean "no danger".
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { renderRecord } from "../../app/static/modules/ui.js";
import { rowsFromRecord } from "../../app/static/modules/view-model.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);

const fld = (value = null, extra = {}) => ({ value, source_quote: null, uncertain: false, origin: "speech", ...extra });
const record = (overrides = {}) => ({
  visit_type: fld("antenatal", { origin: "button" }),
  beneficiary: fld({ id: "B03", name: "लक्ष्मी देवी", score: 1 }, { origin: "button" }),
  visit_date: fld(),
  bp: fld(),
  weight_kg: fld(),
  temperature: fld(),
  hb_g_dl: fld(),
  ifa_given: fld(),
  referral_to: fld(),
  follow_up_date: fld(),
  symptoms: [],
  danger_signs: [],
  ...overrides,
});

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

function render(rec) {
  const rows = rowsFromRecord(rec, { t, todayIso: "2026-11-28", draftSource: "voice" });
  renderRecord({ rows, readbackText: "", t });
  return (key) => doc.getElementById(`record-${key}`);
}

const hintOf = (row) => row.children.filter((child) => child.classList.contains("hint"));
const kinds = (row) => row.children.map((child) => child.localName + (child.classList.contains("hint") ? ".hint" : ""));

test("the words of an empty value no longer say it was not stated, and never say there is no danger", () => {
  const words = DICT["field.none_said"];
  assert.ok(words && words.length > 0);
  assert.doesNotMatch(words, /बताया/, "it still blames the speaker");
  assert.doesNotMatch(words, /no danger/i);
  assert.doesNotMatch(words, /ख़तरा नहीं|खतरा नहीं|कोई ख़तरा/, "it must not read as an all-clear");
});

test("an antenatal BP that was not read is amber and says so in the new words, with the hint after them", () => {
  const row = render(record())("bp");
  assert.equal(row.dataset.status, "amber");
  assert.equal(row.dataset.value, "");
  assert.equal(row.children[1].textContent, DICT["field.none_said"]);
  assert.deepEqual(kinds(row), ["dt", "dd", "dd.hint", "button"]);
  const [hint] = hintOf(row);
  assert.equal(hint.textContent, DICT["numfix.hint"]);
});

test("the hint comes after every other dd of the row and before the button, which stays last", () => {
  const row = render(record())("bp");
  const last = row.children.at(-1);
  assert.equal(last.id, "bp-fix-open");
  const hintAt = row.children.findIndex((child) => child.classList.contains("hint"));
  assert.ok(hintAt > 0);
  assert.ok(row.children.slice(0, hintAt).every((child) => child.localName === "dt" || child.localName === "dd"));
  assert.equal(hintAt, row.children.length - 2, "the button follows the hint at once");
});

test("a BP with a number has no hint, and a BP that was heard but not read has none either", () => {
  const read = render(record({ bp: fld({ sys: 120, dia: 80 }, { source_quote: "एक सौ बीस बटा अस्सी" }) }))("bp");
  assert.deepEqual(hintOf(read), []);
  assert.equal(read.children.at(-1).id, "bp-fix-open", "the button is there all the same");
  const doubtful = render(record({ bp: fld(null, { source_quote: "बीपी", uncertain: true }) }))("bp");
  assert.equal(doubtful.children[1].textContent, DICT["field.unsure"]);
  assert.deepEqual(hintOf(doubtful), []);
});

test("no other row has a hint, and the empty danger row keeps the same words without one", () => {
  const rows = render(record());
  for (const key of ["beneficiary", "visit_type", "danger_signs"]) {
    const row = rows(key);
    assert.ok(row, key);
    assert.deepEqual(hintOf(row), [], key);
    assert.equal(row.querySelector("button"), null, `${key} has no button`);
  }
  const danger = rows("danger_signs");
  assert.equal(danger.dataset.status, "none");
  assert.equal(danger.children[1].textContent, DICT["field.none_said"]);
  assert.equal(danger.children.length, 2, "a label and its words, nothing more");
});

test("the hint is an ordinary dd of the row, so a row is still a label followed by its lines", () => {
  const row = render(record())("bp");
  assert.equal(row.children[0].localName, "dt");
  assert.ok(row.children.slice(1, -1).every((child) => child.localName === "dd"));
});

test("a visit that is not antenatal still has no BP row at all", () => {
  const newborn = render(record({ visit_type: fld("newborn", { origin: "button" }) }));
  assert.equal(newborn("bp"), null);
});

test("every key the hint and the empty value use is in the dictionary", () => {
  for (const key of ["field.none_said", "numfix.hint"]) assert.ok(Object.hasOwn(DICT, key), key);
});
