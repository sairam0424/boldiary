import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import {
  ROW_ORDER,
  dangerBanner,
  dueChip,
  formatDate,
  formatTimer,
  mergeDanger,
  pushLevel,
  rowsFromRecord,
} from "../../app/static/modules/view-model.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = createT(DICT);
const TODAY = "2026-11-28";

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

test("rowsFromRecord marks a clear BP as ok with its quote and source", () => {
  const rec = record({
    beneficiary: fld(
      { id: "B16", name: "लक्ष्मी देवी", score: 1 },
      { source_quote: "लक्ष्मी देवी", origin: "button" },
    ),
    visit_type: fld("antenatal", { origin: "button" }),
    bp: fld({ sys: 150, dia: 100 }, { source_quote: "एक सौ पचास बटा सौ" }),
    symptoms: [{ id: "fever", negated: true, uncertain: false, source_quote: "बुखार नहीं है" }],
  });
  const rows = rowsFromRecord(rec, { t, todayIso: TODAY, draftSource: "speech" });

  assert.deepEqual(rowOf(rows, "bp"), {
    key: "bp",
    labelKey: "field.bp",
    status: "ok",
    valueText: "150/100",
    valueKey: null,
    quote: "एक सौ पचास बटा सौ",
    sourceKey: "src.voice",
    required: false,
    dataValue: "150/100",
  });
  assert.equal(rowOf(rows, "beneficiary").sourceKey, "src.list");
  assert.equal(rowOf(rows, "visit_type").sourceKey, "src.button");
  assert.equal(rowOf(rows, "visit_type").valueKey, "visit.antenatal");
  assert.equal(rowOf(rows, "symptoms").valueText, t("symptom.negated", { q: "बुखार नहीं है" }));

  const typed = rowsFromRecord(rec, { t, todayIso: TODAY, draftSource: "typed" });
  assert.equal(rowOf(typed, "bp").sourceKey, "src.typed");
  assert.equal(rowOf(typed, "beneficiary").sourceKey, "src.list");

  const sample = rowsFromRecord(rec, { t, todayIso: TODAY, draftSource: "sample" });
  assert.equal(rowOf(sample, "bp").sourceKey, "src.voice");

  const corrected = rowsFromRecord(
    record({ follow_up_date: fld("2026-11-30", { source_quote: "परसों", origin: "correction" }) }),
    { t, todayIso: TODAY, draftSource: "speech" },
  );
  assert.equal(rowOf(corrected, "follow_up_date").sourceKey, "src.correction");
  const defaulted = rowsFromRecord(
    record({ visit_date: fld(TODAY, { origin: "default" }) }),
    { t, todayIso: TODAY, draftSource: "speech" },
  );
  assert.equal(rowOf(defaulted, "visit_date").sourceKey, "src.default");
  assert.equal(rowOf(defaulted, "visit_date").dataValue, TODAY);
});

test("an uncertain value is amber and keeps its value and quote", () => {
  const rec = record({ bp: fld({ sys: 130, dia: 90 }, { source_quote: "एक तीस बटा नब्बे", uncertain: true }) });
  const row = rowOf(rowsFromRecord(rec, { t, todayIso: TODAY, draftSource: "speech" }), "bp");
  assert.equal(row.status, "amber");
  assert.equal(row.valueText, "130/90");
  assert.equal(row.quote, "एक तीस बटा नब्बे");
});

test("a missing required field is amber, an absent optional one has no row", () => {
  const rows = rowsFromRecord(record(), { t, todayIso: TODAY, draftSource: "speech" });
  const beneficiary = rowOf(rows, "beneficiary");
  assert.equal(beneficiary.status, "amber");
  assert.equal(beneficiary.valueKey, "field.required");
  assert.equal(beneficiary.valueText, null);
  assert.equal(beneficiary.required, true);
  assert.equal(beneficiary.dataValue, "");
  assert.equal(beneficiary.sourceKey, null);
  assert.equal(rowOf(rows, "visit_type").valueKey, "field.required");
  assert.equal(rowOf(rows, "weight_kg"), undefined);
  assert.equal(rowOf(rows, "bp"), undefined);

  const notSure = record({ weight_kg: fld(null, { source_quote: "एक सौ बीस किलो", uncertain: true }) });
  const weight = rowOf(rowsFromRecord(notSure, { t, todayIso: TODAY, draftSource: "speech" }), "weight_kg");
  assert.equal(weight.status, "amber");
  assert.equal(weight.valueKey, "field.unsure");
  assert.equal(weight.quote, "एक सौ बीस किलो");

  const antenatal = record({ visit_type: fld("antenatal", { origin: "button" }) });
  const bp = rowOf(rowsFromRecord(antenatal, { t, todayIso: TODAY, draftSource: "speech" }), "bp");
  assert.equal(bp.status, "amber");
  assert.equal(bp.valueKey, "field.none_said");
  const newborn = record({ visit_type: fld("newborn", { origin: "button" }) });
  assert.equal(rowOf(rowsFromRecord(newborn, { t, todayIso: TODAY, draftSource: "speech" }), "bp"), undefined);
});

test("empty danger signs read as not said, never as no danger", () => {
  const rows = rowsFromRecord(record(), { t, todayIso: TODAY, draftSource: "speech" });
  const row = rowOf(rows, "danger_signs");
  assert.equal(row.status, "none");
  assert.equal(row.valueKey, "field.none_said");
  assert.equal(row.valueText, null);
  assert.doesNotMatch(JSON.stringify(row), /no danger/i);
  assert.doesNotMatch(JSON.stringify(Object.values(DICT)), /no danger/i);

  const red = rowOf(
    rowsFromRecord(record({ danger_signs: [flag("ANC_BLEEDING", "red", "खून आ रहा है")] }), {
      t,
      todayIso: TODAY,
      draftSource: "speech",
    }),
    "danger_signs",
  );
  assert.equal(red.status, "ok");
  assert.equal(red.valueText, "खून आ रहा है");
  assert.equal(red.dataValue, "ANC_BLEEDING");

  const check = rowOf(
    rowsFromRecord(record({ danger_signs: [flag("ANC_FEVER", "check", "बुखार था")] }), {
      t,
      todayIso: TODAY,
      draftSource: "speech",
    }),
    "danger_signs",
  );
  assert.equal(check.status, "amber");
});

test("dangerBanner is red, check-only or absent", () => {
  assert.deepEqual(dangerBanner([flag("ANC_BLEEDING", "red", "खून आ रहा है")]), {
    level: "red",
    chips: ["खून आ रहा है"],
  });
  assert.deepEqual(dangerBanner([flag("ANC_FEVER", "check", "बुखार था")]), {
    level: "check",
    chips: ["बुखार था"],
  });
  assert.equal(dangerBanner([]), null);
  const mixed = dangerBanner([flag("ANC_FEVER", "check", "बुखार था"), flag("ANC_BLEEDING", "red", "खून आ रहा है")]);
  assert.equal(mixed.level, "red");
  assert.deepEqual(mixed.chips, ["खून आ रहा है", "बुखार था"]);
});

test("mergeDanger is a union by code, red beats check and nothing is removed", () => {
  const prev = Object.freeze([
    Object.freeze(flag("ANC_FEVER", "check", "बुखार था")),
    Object.freeze(flag("ANC_BLEEDING", "red", "खून आ रहा है")),
  ]);
  const next = Object.freeze([
    Object.freeze(flag("ANC_FEVER", "red", "तेज़ बुखार")),
    Object.freeze(flag("ANC_BLEEDING", "check", "खून आया था")),
    Object.freeze(flag("ANC_HIGH_BP", "check", "एक सौ चालीस बटा नब्बे")),
  ]);
  const merged = mergeDanger(prev, next);
  assert.notEqual(merged, prev);
  assert.deepEqual(
    merged.map((f) => [f.code, f.level]),
    [
      ["ANC_FEVER", "red"],
      ["ANC_BLEEDING", "red"],
      ["ANC_HIGH_BP", "check"],
    ],
  );
  assert.deepEqual(
    mergeDanger(prev, []).map((f) => f.code),
    ["ANC_FEVER", "ANC_BLEEDING"],
  );
  assert.deepEqual(mergeDanger([], []), []);
  assert.equal(prev.length, 2);
  assert.equal(next.length, 3);
});

test("dueChip names today, tomorrow, the day after, overdue and a day count", () => {
  assert.deepEqual(dueChip(0), { key: "due.today" });
  assert.deepEqual(dueChip(1), { key: "due.tomorrow" });
  assert.deepEqual(dueChip(2), { key: "due.day_after" });
  assert.deepEqual(dueChip(-2), { key: "due.overdue" });
  assert.deepEqual(dueChip(3), { key: "due.in_days", n: 3 });
});

test("pushLevel returns a new array of at most 48 values clamped to 0..1", () => {
  const empty = Object.freeze([]);
  assert.deepEqual(pushLevel(empty, 0.25), [0.25]);
  assert.deepEqual(pushLevel([], 7), [1]);
  assert.deepEqual(pushLevel([], -3), [0]);
  assert.deepEqual(pushLevel([], Number.NaN), [0]);
  const full = Object.freeze(Array.from({ length: 48 }, (_, i) => i / 100));
  const next = pushLevel(full, 0.9);
  assert.notEqual(next, full);
  assert.equal(next.length, 48);
  assert.equal(next[0], full[1]);
  assert.equal(next[47], 0.9);
  assert.equal(full.length, 48);
});

test("formatTimer shows minutes and seconds, rounding down", () => {
  assert.equal(formatTimer(0), "00:00");
  assert.equal(formatTimer(12345), "00:12");
  assert.equal(formatTimer(61999), "01:01");
  assert.equal(formatTimer(-5), "00:00");
});

test("formatDate adds a relative word only for today, tomorrow and the day after", () => {
  assert.equal(formatDate("2026-12-01", "2026-11-30"), "कल (मंगल 1 दिसं)");
  assert.ok(formatDate("2026-11-30", "2026-11-30").startsWith("आज ("));
  assert.ok(formatDate("2026-12-02", "2026-11-30").startsWith("परसों ("));
  const later = formatDate("2026-12-05", "2026-11-30");
  assert.doesNotMatch(later, /^(आज|कल|परसों)/);
  assert.match(later, /शनि 5 दिसं/);
  const earlier = formatDate("2026-11-29", "2026-11-30");
  assert.doesNotMatch(earlier, /^(आज|कल|परसों)/);
  assert.match(earlier, /रवि 29 नव/);
});

test("ROW_ORDER lists the twelve record rows in display order", () => {
  assert.deepEqual(ROW_ORDER, [
    "beneficiary",
    "visit_type",
    "visit_date",
    "bp",
    "weight_kg",
    "temperature",
    "hb_g_dl",
    "symptoms",
    "danger_signs",
    "ifa_given",
    "referral_to",
    "follow_up_date",
  ]);
});
