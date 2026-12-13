// The error line of the BP panel is tied to the box at fault: a screen reader that lands on the box reads
// the printed range and then the message. Only the box at fault carries the link; the range is never lost.
import "./support/fake-dom-inputs.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { BP_FIX } from "../../app/static/modules/numeric-fix.js";
import { openNumericFix, showNumericFixMessage } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";
import { pressKey, typeInto } from "./support/fake-dom-inputs.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = createT(HINDI);

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
  openNumericFix({ spec: BP_FIX, t, onSend: () => {} });
});
afterEach(() => {
  delete globalThis.document;
});

const box = (name) => doc.getElementById(`numfix-${name}`);
const describedBy = (name) => box(name).getAttribute("aria-describedby");

test("each box starts out described by its printed range only", () => {
  assert.equal(describedBy("sys"), "numfix-sys-range");
  assert.equal(describedBy("dia"), "numfix-dia-range");
});

test("the range element the box points to exists", () => {
  for (const name of ["sys", "dia"])
    assert.ok(doc.getElementById(`numfix-${name}-range`), `${name} range`);
  assert.ok(doc.getElementById("numfix-message"));
});

test("a message about a box links that box to the message, after its range", () => {
  showNumericFixMessage("ऊपर का नंबर ठीक कीजिए", "sys");
  assert.equal(describedBy("sys"), "numfix-sys-range numfix-message");
  assert.equal(box("sys").getAttribute("aria-invalid"), "true");
  assert.equal(describedBy("dia"), "numfix-dia-range", "the other box is untouched");
  assert.equal(doc.getElementById("numfix-message").getAttribute("role"), "alert");
});

test("the link is in place when the focus arrives", () => {
  let seen = null;
  const sys = box("sys");
  const realFocus = sys.focus.bind(sys);
  sys.focus = (...args) => {
    seen = sys.getAttribute("aria-describedby");
    return realFocus(...args);
  };
  showNumericFixMessage("ऊपर का नंबर ठीक कीजिए", "sys");
  assert.equal(seen, "numfix-sys-range numfix-message");
});

test("clearing the message takes the link down and keeps the range", () => {
  showNumericFixMessage("ऊपर का नंबर ठीक कीजिए", "sys");
  showNumericFixMessage("");
  assert.equal(describedBy("sys"), "numfix-sys-range");
  assert.equal(describedBy("dia"), "numfix-dia-range");
  assert.equal(box("sys").getAttribute("aria-invalid"), null);
});

test("a message about the other box moves the link to it", () => {
  showNumericFixMessage("ऊपर का नंबर ठीक कीजिए", "sys");
  showNumericFixMessage("नीचे का नंबर ठीक कीजिए", "dia");
  assert.equal(describedBy("sys"), "numfix-sys-range");
  assert.equal(describedBy("dia"), "numfix-dia-range numfix-message");
});

test("a message with no box named links nothing", () => {
  showNumericFixMessage("कुछ ठीक कीजिए");
  assert.equal(describedBy("sys"), "numfix-sys-range");
  assert.equal(describedBy("dia"), "numfix-dia-range");
});

test("a refused send links the box at fault, and typing takes the link down", () => {
  typeInto(box("sys"), "999");
  typeInto(box("dia"), "100");
  pressKey(box("sys"), "Enter");
  assert.equal(describedBy("sys"), "numfix-sys-range numfix-message");
  typeInto(box("sys"), "150");
  assert.equal(describedBy("sys"), "numfix-sys-range");
  assert.equal(doc.getElementById("numfix-message").hidden, true);
});
