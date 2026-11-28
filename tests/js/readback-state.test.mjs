import assert from "node:assert/strict";
import { test } from "node:test";
import { draftWithHousehold } from "../../app/static/modules/household-select.js";
import {
  afterHouseholdChange,
  hasReadback,
  withoutReadback,
} from "../../app/static/modules/readback-state.js";

const LAXMI = Object.freeze({ id: "B03", name_hi: "लक्ष्मी देवी", category: "antenatal" });
const EMPTY = Object.freeze({ value: null, source_quote: null, uncertain: false, origin: "speech" });
const CLIP = Promise.resolve({ text: "पुराना वाक्य", url: "/tts/old.wav" });

const draftOf = () =>
  Object.freeze({
    record: Object.freeze({
      beneficiary: EMPTY,
      visit_type: EMPTY,
      symptoms: [],
      danger_signs: [],
    }),
    red: [],
    missing: ["beneficiary", "visit_type"],
    readback: Object.freeze({ text: "पुराना वाक्य", clip: CLIP }),
    transcript: "रिपोर्ट",
    source: "typed",
    danger: [],
  });

test("a draft has a read-back only while it holds a sentence to say", () => {
  assert.equal(hasReadback(draftOf()), true);
  assert.equal(hasReadback({ readback: { text: "", clip: null } }), false);
  assert.equal(hasReadback({ readback: null }), false);
  assert.equal(hasReadback({}), false);
  assert.equal(hasReadback(null), false);
});

test("withoutReadback drops the sentence and its clip and leaves the rest as it was", () => {
  const before = draftOf();
  const after = withoutReadback(before);
  assert.notEqual(after, before);
  assert.equal(hasReadback(after), false);
  assert.equal(after.readback.clip, null);
  assert.equal(after.record, before.record);
  assert.equal(after.transcript, before.transcript);
  assert.deepEqual(after.danger, before.danger);
  assert.equal(before.readback.text, "पुराना वाक्य", "the draft that was passed in is not changed");
});

test("a pick that changed who the visit is for takes the old sentence and clip away", () => {
  const before = draftOf();
  const picked = draftWithHousehold(before, LAXMI);
  const after = afterHouseholdChange(before, picked);
  assert.equal(after.record.beneficiary.value.name, "लक्ष्मी देवी");
  assert.equal(hasReadback(after), false);
  assert.equal(after.readback.clip, null);
});

test("a change that left the draft alone keeps its sentence", () => {
  const before = draftOf();
  const dropped = draftWithHousehold(before, null);
  assert.equal(dropped, before, "putting down a card that was never picked changes nothing");
  assert.equal(afterHouseholdChange(before, dropped), before);
  assert.equal(hasReadback(before), true);
});
