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

test("a doubtful value shows a visible marker with a decorative glyph, beside its value", () => {
  const row = render(
    record({ bp: fld({ sys: 150, dia: 100 }, { source_quote: "एक सौ पचास बटा सौ", uncertain: true }) }),
  )("bp");
  assert.equal(row.dataset.status, "amber");
  const note = row.querySelector(".unsure");
  assert.ok(note, "the amber row has no marker");
  assert.equal(note.localName, "dd");
  const [glyph, words] = note.children;
  assert.equal(glyph.getAttribute("aria-hidden"), "true", "the glyph is not read out");
  assert.ok(glyph.textContent.length > 0);
  assert.equal(words.textContent, "पक्का नहीं, कृपया जाँचिए");
  assert.equal(words.getAttribute("aria-hidden"), null, "the words are in the accessibility tree");
  const order = row.children.map((child) => child.textContent);
  assert.equal(order[1], "150/100");
  assert.ok(order[2].endsWith("पक्का नहीं, कृपया जाँचिए"), "the marker follows the value");
});

test("a sure value shows no marker", () => {
  const row = render(record({ bp: fld({ sys: 120, dia: 80 }, { source_quote: "एक सौ बीस बटा अस्सी" }) }))("bp");
  assert.equal(row.dataset.status, "ok");
  assert.equal(row.querySelector(".unsure"), null);
});
