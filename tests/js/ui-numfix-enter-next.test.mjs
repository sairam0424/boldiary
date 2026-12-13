// Drives ui.js and the panel's own spec: Enter in the upper BP box, once its number is in range and the lower
// box is empty, moves the focus to the lower box and does nothing else (nothing is said, nothing is sent).
import "./support/fake-dom-inputs.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { BP_FIX } from "../../app/static/modules/numeric-fix.js";
import { openNumericFix } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";
import { pressKey, typeInto } from "./support/fake-dom-inputs.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = createT(HINDI);

let doc;
let sent;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
  sent = [];
  openNumericFix({ spec: BP_FIX, t, onSend: (values) => sent.push(values) });
});
afterEach(() => {
  delete globalThis.document;
});

const box = (name) => doc.getElementById(`numfix-${name}`);
const message = () => doc.getElementById("numfix-message");

test("Enter in the upper box with a good number and an empty lower box moves to the lower box", () => {
  assert.equal(doc.activeElement, box("sys"), "the panel opens with the focus in the upper box");
  typeInto(box("sys"), "150");
  const event = pressKey(box("sys"), "Enter");
  assert.equal(event.defaultPrevented, true);
  assert.equal(doc.activeElement, box("dia"));
  assert.equal(message().hidden, true, "nothing is said");
  assert.equal(message().textContent, "");
  assert.equal(box("sys").getAttribute("aria-invalid"), null);
  assert.deepEqual(sent, [], "nothing is sent");
});

test("a number outside the bounds keeps its message and its focus", () => {
  typeInto(box("sys"), "999");
  typeInto(box("dia"), "100");
  box("sys").focus();
  pressKey(box("sys"), "Enter");
  assert.equal(message().hidden, false);
  assert.equal(message().textContent, t("numfix.sys_range", { min: 60, max: 260 }));
  assert.equal(doc.activeElement, box("sys"));
  assert.equal(box("sys").getAttribute("aria-invalid"), "true");
  assert.deepEqual(sent, []);
});

test("an empty upper box still says both numbers are needed and keeps the focus", () => {
  pressKey(box("sys"), "Enter");
  assert.equal(message().textContent, HINDI["numfix.need_both"]);
  assert.equal(doc.activeElement, box("sys"));
  assert.deepEqual(sent, []);
});

test("with both boxes filled, Enter in the upper box sends once", () => {
  typeInto(box("sys"), "150");
  typeInto(box("dia"), "100");
  pressKey(box("sys"), "Enter");
  assert.deepEqual(sent, [{ sys: "150", dia: "100" }]);
});

test("Enter in the lower box is as before: an empty one says so and keeps the focus there", () => {
  typeInto(box("sys"), "150");
  box("dia").focus();
  pressKey(box("dia"), "Enter");
  assert.equal(message().textContent, HINDI["numfix.need_both"]);
  assert.equal(doc.activeElement, box("dia"));
  assert.deepEqual(sent, []);
});

test("Enter in the lower box of a full panel sends once", () => {
  typeInto(box("sys"), "150");
  typeInto(box("dia"), "100");
  pressKey(box("dia"), "Enter");
  assert.deepEqual(sent, [{ sys: "150", dia: "100" }]);
});
