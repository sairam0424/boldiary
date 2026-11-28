import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { rowsFromRecord } from "../../app/static/modules/view-model.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = createT(DICT);
const TODAY = "2026-11-28";
const CTX = { t, todayIso: TODAY, draftSource: "voice" };

const fld = (value = null, extra = {}) => ({
  value,
  source_quote: null,
  uncertain: false,
  origin: "speech",
  ...extra,
});

function record(overrides = {}) {
  return {
    visit_type: fld(),
    beneficiary: fld(),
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
  };
}

const rowOf = (rows, key) => rows.find((r) => r.key === key);
const flag = (code, level, quote) => ({ code, level, source_quote: quote, sources: ["lexicon"] });

test("a doubtful value that was heard carries a text marker, so colour is not the only cue", () => {
  const rec = record({ bp: fld({ sys: 150, dia: 100 }, { source_quote: "एक सौ पचास बटा सौ", uncertain: true }) });
  const row = rowOf(rowsFromRecord(rec, CTX), "bp");
  assert.equal(row.status, "amber");
  assert.equal(row.valueText, "150/100");
  assert.equal(row.markerKey, "field.unsure_value");
  assert.equal(t(row.markerKey), "पक्का नहीं, कृपया जाँचिए");
});

test("a sure value has no marker at all", () => {
  const rec = record({ bp: fld({ sys: 150, dia: 100 }, { source_quote: "एक सौ पचास बटा सौ" }) });
  const row = rowOf(rowsFromRecord(rec, CTX), "bp");
  assert.equal(row.status, "ok");
  assert.equal(Object.hasOwn(row, "markerKey"), false);
});

test("every kind of value that can be doubtful gets the marker", () => {
  const rec = record({
    visit_type: fld("antenatal", { uncertain: true }),
    beneficiary: fld({ id: "B03", name: "लक्ष्मी देवी", score: 0.7 }, { uncertain: true }),
    visit_date: fld(TODAY, { uncertain: true }),
    weight_kg: fld(58, { uncertain: true }),
    temperature: fld({ value: 101, unit: "F" }, { uncertain: true }),
    hb_g_dl: fld(9.5, { uncertain: true }),
    ifa_given: fld(true, { uncertain: true }),
    referral_to: fld("PHC", { uncertain: true }),
    follow_up_date: fld("2026-11-30", { uncertain: true }),
    symptoms: [{ id: "fever", negated: false, uncertain: true, source_quote: "बुखार था" }],
    danger_signs: [flag("ANC_FEVER", "check", "बुखार था")],
  });
  const rows = rowsFromRecord(rec, CTX);
  for (const key of [
    "visit_type",
    "beneficiary",
    "visit_date",
    "weight_kg",
    "temperature",
    "hb_g_dl",
    "ifa_given",
    "referral_to",
    "follow_up_date",
    "symptoms",
    "danger_signs",
  ]) {
    const row = rowOf(rows, key);
    assert.equal(row.status, "amber", key);
    assert.equal(row.markerKey, "field.unsure_value", key);
  }
});

test("a symptom list or danger list with only sure items has no marker", () => {
  const rec = record({
    symptoms: [{ id: "fever", negated: true, uncertain: false, source_quote: "बुखार नहीं है" }],
    danger_signs: [flag("ANC_BLEEDING", "red", "खून आ रहा है")],
  });
  const rows = rowsFromRecord(rec, CTX);
  assert.equal(Object.hasOwn(rowOf(rows, "symptoms"), "markerKey"), false);
  assert.equal(Object.hasOwn(rowOf(rows, "danger_signs"), "markerKey"), false);
});

test("a row without a value keeps its own text and gets no marker", () => {
  const rec = record({
    weight_kg: fld(null, { source_quote: "एक सौ बीस किलो", uncertain: true }),
    visit_type: fld(),
  });
  const rows = rowsFromRecord(rec, CTX);
  const weight = rowOf(rows, "weight_kg");
  assert.equal(weight.valueKey, "field.unsure");
  assert.equal(Object.hasOwn(weight, "markerKey"), false);
  assert.equal(Object.hasOwn(rowOf(rows, "visit_type"), "markerKey"), false);
  assert.equal(Object.hasOwn(rowOf(rows, "danger_signs"), "markerKey"), false);
});

test("the marker text exists in the dictionary", () => {
  assert.equal(typeof DICT["field.unsure_value"], "string");
  assert.ok(DICT["field.unsure_value"].trim().length > 0);
});
