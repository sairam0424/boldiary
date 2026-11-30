// The BP fix: the two numbers a person may type, the text they become and the words said when they do not fit.
// The bounds are the server reader's (app/domain/bp.py); tests/unit/test_numeric_fix_bounds.py keeps them equal.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import {
  BP_FIX,
  DIA_MAX,
  DIA_MIN,
  SYS_MAX,
  SYS_MIN,
  composeBp,
  previewBp,
  validateBp,
} from "../../app/static/modules/numeric-fix.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = createT(DICT);

test("the bounds are the ones the server reads: 60 to 260 over 30 to 160", () => {
  assert.deepEqual([SYS_MIN, SYS_MAX, DIA_MIN, DIA_MAX], [60, 260, 30, 160]);
});

test("the text sent is the typed one, with Latin letters: BP 150/100", () => {
  assert.equal(composeBp(150, 100), "BP 150/100");
  assert.equal(composeBp(60, 30), "BP 60/30");
});

test("two good numbers are accepted and give the text to send", () => {
  assert.deepEqual(validateBp({ sys: "150", dia: "100" }), { ok: true, sys: 150, dia: 100, text: "BP 150/100" });
  assert.deepEqual(validateBp({ sys: " 120 ", dia: "80" }), { ok: true, sys: 120, dia: 80, text: "BP 120/80" });
});

test("the edges of both ranges are accepted", () => {
  assert.equal(validateBp({ sys: "260", dia: "160" }).ok, true);
  assert.equal(validateBp({ sys: "60", dia: "30" }).ok, true);
  assert.equal(validateBp({ sys: "61", dia: "60" }).ok, true);
});

test("one past an edge is refused with a message about that number", () => {
  const high = validateBp({ sys: "261", dia: "100" });
  assert.deepEqual([high.ok, high.field, high.messageKey], [false, "sys", "numfix.sys_range"]);
  assert.deepEqual(high.params, { min: SYS_MIN, max: SYS_MAX });
  const low = validateBp({ sys: "59", dia: "30" });
  assert.deepEqual([low.ok, low.field, low.messageKey], [false, "sys", "numfix.sys_range"]);
  const diaHigh = validateBp({ sys: "200", dia: "161" });
  assert.deepEqual([diaHigh.ok, diaHigh.field, diaHigh.messageKey], [false, "dia", "numfix.dia_range"]);
  assert.deepEqual(diaHigh.params, { min: DIA_MIN, max: DIA_MAX });
  const diaLow = validateBp({ sys: "100", dia: "29" });
  assert.deepEqual([diaLow.ok, diaLow.field, diaLow.messageKey], [false, "dia", "numfix.dia_range"]);
});

test("the upper number must be greater than the lower one; equal is refused", () => {
  for (const [sys, dia] of [["100", "100"], ["90", "120"], ["160", "160"]]) {
    const result = validateBp({ sys, dia });
    assert.deepEqual([result.ok, result.messageKey], [false, "numfix.order"], `${sys}/${dia}`);
  }
});

test("a blank box is refused first, and the message names the box to fill", () => {
  assert.deepEqual(validateBp({ sys: "", dia: "80" }), { ok: false, field: "sys", messageKey: "numfix.need_both" });
  assert.deepEqual(validateBp({ sys: "120", dia: "  " }), { ok: false, field: "dia", messageKey: "numfix.need_both" });
  assert.equal(validateBp({ sys: undefined, dia: null }).messageKey, "numfix.need_both");
});

test("only whole numbers count: a fraction, a sign, a letter or an exponent is not a pressure", () => {
  for (const text of ["150.5", "-150", "1e2", "abc", "15 0", "+150", "१५०"]) {
    const result = validateBp({ sys: text, dia: "80" });
    assert.deepEqual([result.ok, result.field, result.messageKey], [false, "sys", "numfix.sys_range"], text);
  }
});

test("the text sent is made from the numbers, never from the raw box text", () => {
  assert.equal(validateBp({ sys: "090", dia: "060" }).text, "BP 90/60");
  assert.equal(validateBp({ sys: "0150", dia: "100" }).ok, false, "more than three digits is no pressure");
});

test("the preview is the text that will be sent, and shows a dash for a box not filled yet", () => {
  assert.equal(previewBp({ sys: "150", dia: "100" }), "BP 150/100");
  assert.equal(previewBp({ sys: "150", dia: "" }), "BP 150/–");
  assert.equal(previewBp({ sys: "", dia: "" }), "BP –/–");
  assert.equal(previewBp({ sys: "abc", dia: "100" }), "BP –/100");
  const ok = validateBp({ sys: "150", dia: "100" });
  assert.equal(previewBp({ sys: "150", dia: "100" }), ok.text);
});

test("the field spec names two number boxes with the bounds of the ranges", () => {
  assert.equal(BP_FIX.rowKey, "bp");
  assert.deepEqual(
    BP_FIX.fields.map(({ name, min, max }) => [name, min, max]),
    [
      ["sys", 60, 260],
      ["dia", 30, 160],
    ],
  );
  assert.ok(Object.isFrozen(BP_FIX) && Object.isFrozen(BP_FIX.fields));
});

test("every dictionary key the spec and the messages name exists, and a range message shows its numbers", () => {
  const keys = [
    BP_FIX.titleKey,
    BP_FIX.titleGlossKey,
    ...BP_FIX.fields.flatMap((field) => [field.labelKey, field.glossKey]),
    "numfix.need_both",
    "numfix.sys_range",
    "numfix.dia_range",
    "numfix.order",
    "numfix.refused",
  ];
  for (const key of keys) assert.ok(Object.hasOwn(DICT, key) && DICT[key].length > 0, key);
  assert.match(t("numfix.sys_range", { min: SYS_MIN, max: SYS_MAX }), /60/);
  assert.match(t("numfix.sys_range", { min: SYS_MIN, max: SYS_MAX }), /260/);
  assert.match(t("numfix.dia_range", { min: DIA_MIN, max: DIA_MAX }), /30/);
  assert.match(t("numfix.dia_range", { min: DIA_MIN, max: DIA_MAX }), /160/);
  assert.doesNotMatch(t("numfix.sys_range", { min: SYS_MIN, max: SYS_MAX }), /\{/);
});
