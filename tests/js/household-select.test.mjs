import assert from "node:assert/strict";
import { test } from "node:test";
import { draftWithHousehold } from "../../app/static/modules/household-select.js";

const LAXMI = Object.freeze({ id: "B03", name_hi: "लक्ष्मी देवी", category: "antenatal" });
const SUNITA = Object.freeze({ id: "B07", name_hi: "सुनीता देवी", category: "newborn" });

const EMPTY = Object.freeze({ value: null, source_quote: null, uncertain: false, origin: "speech" });
const fld = (value, origin = "speech", quote = null) =>
  Object.freeze({ value, source_quote: quote, uncertain: false, origin });
const person = (entry, origin, quote = null) =>
  fld({ id: entry.id, name: entry.name_hi, score: 1 }, origin, quote);

const RED = Object.freeze({
  code: "ANC_HEADACHE_VISION",
  level: "red",
  source_quote: "तेज़ सिरदर्द",
  sources: ["lexicon"],
});

function draftOf(recordPatch = {}, extra = {}) {
  const record = Object.freeze({
    transcript: "बीपी एक सौ बीस बटा अस्सी\nनहीं फॉलो अप परसों",
    visit_type: EMPTY,
    beneficiary: EMPTY,
    bp: fld({ sys: 120, dia: 80 }, "speech", "एक सौ बीस बटा अस्सी"),
    follow_up_date: fld("2026-11-30", "correction", "परसों"),
    symptoms: [],
    danger_signs: [RED],
    ...recordPatch,
  });
  return Object.freeze({
    record,
    red: ["ANC_HEADACHE_VISION"],
    missing: ["beneficiary", "visit_type"],
    readback: { text: "पढ़ा हुआ", url: null },
    transcript: "बीपी एक सौ बीस बटा अस्सी",
    source: "typed",
    danger: [RED],
    ...extra,
  });
}

test("picking a household sets only the beneficiary and the visit type", () => {
  const before = draftOf();
  const after = draftWithHousehold(before, LAXMI);
  assert.deepEqual(after.record.beneficiary, person(LAXMI, "button"));
  assert.deepEqual(after.record.visit_type, fld("antenatal", "default"));
  assert.deepEqual(after.missing, []);
  assert.equal(after.record.bp, before.record.bp);
  assert.equal(after.record.follow_up_date, before.record.follow_up_date);
  assert.equal(after.record.transcript, before.record.transcript);
  assert.equal(after.record.danger_signs, before.record.danger_signs);
  assert.equal(after.danger, before.danger);
  assert.equal(after.red, before.red);
  assert.equal(after.readback, before.readback);
  assert.equal(after.transcript, before.transcript);
});

test("a correction made before the household was picked survives the pick", () => {
  const after = draftWithHousehold(draftOf(), LAXMI);
  assert.equal(after.record.follow_up_date.value, "2026-11-30");
  assert.equal(after.record.follow_up_date.origin, "correction");
  assert.deepEqual(after.record.danger_signs, [RED]);
  assert.deepEqual(after.danger, [RED]);
});

test("a spoken visit type is not replaced by the card's", () => {
  const spoken = fld("newborn", "speech", "नवजात");
  const after = draftWithHousehold(draftOf({ visit_type: spoken }), LAXMI);
  assert.equal(after.record.visit_type, spoken);
  assert.deepEqual(after.record.beneficiary, person(LAXMI, "button"));
});

test("a second card replaces the first one and its default visit type", () => {
  const first = draftWithHousehold(draftOf(), LAXMI);
  const second = draftWithHousehold(first, SUNITA);
  assert.deepEqual(second.record.beneficiary, person(SUNITA, "button"));
  assert.deepEqual(second.record.visit_type, fld("newborn", "default"));
});

test("putting the card down gives back a name that was heard", () => {
  const heard = person(SUNITA, "speech", "सुनीता देवी");
  const heardType = fld("newborn", "default");
  const start = draftOf({ beneficiary: heard, visit_type: heardType }, { missing: [] });
  const picked = draftWithHousehold(start, LAXMI);
  assert.deepEqual(picked.record.beneficiary, person(LAXMI, "button"));
  const dropped = draftWithHousehold(picked, null);
  assert.equal(dropped.record.beneficiary, heard);
  assert.equal(dropped.record.visit_type, heardType);
  assert.deepEqual(dropped.missing, []);
});

test("putting the card down empties what only the card had set", () => {
  const picked = draftWithHousehold(draftOf(), LAXMI);
  const dropped = draftWithHousehold(picked, null);
  assert.deepEqual(dropped.record.beneficiary, EMPTY);
  assert.deepEqual(dropped.record.visit_type, EMPTY);
  assert.deepEqual(dropped.missing, ["beneficiary", "visit_type"]);
  assert.equal(dropped.record.follow_up_date, picked.record.follow_up_date);
  assert.equal(dropped.danger, picked.danger);
});

test("putting the card down changes nothing when no card had been picked", () => {
  const heard = person(SUNITA, "speech", "सुनीता देवी");
  const start = draftOf({ beneficiary: heard, visit_type: fld("newborn", "default") }, { missing: [] });
  assert.equal(draftWithHousehold(start, null), start);
  const corrected = draftOf({ beneficiary: person(SUNITA, "correction", "सुनीता देवी") });
  assert.equal(draftWithHousehold(corrected, null), corrected);
});

test("the draft that was passed in is never changed", () => {
  const before = draftOf();
  const snapshot = JSON.stringify(before);
  draftWithHousehold(before, LAXMI);
  draftWithHousehold(draftWithHousehold(before, LAXMI), null);
  assert.equal(JSON.stringify(before), snapshot);
});
