// The send button of the BP panel is switched off (aria-disabled, grey) until both numbers can be sent: both
// are in, each inside its bounds, the upper one above the lower one. It is not the `disabled` attribute: the
// button stays in the tab order and a press on it is answered with the existing words about the number at
// fault (the mark and the focus go to that box), and nothing is sent for it. Enter in a box does the same.
// This file drives ui.js and the panel's own spec, with the page's send reduced to a recorder.
import "./support/fake-dom-inputs.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { BP_FIX } from "../../app/static/modules/numeric-fix.js";
import { pressSend, syncSendGate } from "../../app/static/modules/send-gate.js";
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

const send = () => doc.getElementById("numfix-send");
const box = (name) => doc.getElementById(`numfix-${name}`);
const fill = (sys, dia) => {
  typeInto(box("sys"), sys);
  typeInto(box("dia"), dia);
};
const state = () => send().getAttribute("aria-disabled");
const message = () => doc.getElementById("numfix-message");

test("an empty panel opens with Send switched off", () => {
  assert.equal(state(), "true");
});

test("a half-filled panel keeps Send off, whichever box is empty", () => {
  typeInto(box("sys"), "150");
  assert.equal(state(), "true", "the lower number is missing");
  fill("", "100");
  assert.equal(state(), "true", "the upper number is missing");
});

test("numbers outside their bounds keep Send off", () => {
  for (const [sys, dia] of [
    ["59", "40"],
    ["261", "100"],
    ["150", "29"],
    ["150", "161"],
    ["80", "80"],
    ["70", "90"],
  ]) {
    fill(sys, dia);
    assert.equal(state(), "true", `${sys}/${dia} is not a pressure that can be sent`);
  }
});

test("the bounds themselves are good: 60/30 and 260/160 turn Send on", () => {
  fill("60", "30");
  assert.equal(state(), "false");
  fill("260", "160");
  assert.equal(state(), "false");
});

test("Send turns on when both numbers are good, and off again when one is mended into a bad one", () => {
  fill("150", "100");
  assert.equal(state(), "false");
  typeInto(box("sys"), "300");
  assert.equal(state(), "true");
  typeInto(box("sys"), "150");
  assert.equal(state(), "false");
});

test("a button that is switched off stays a button that can be reached and pressed: it is not `disabled`", () => {
  assert.equal(state(), "true");
  assert.notEqual(send().disabled, true);
  assert.equal(send().getAttribute("disabled"), null);
});

test("a press on a switched-off Send sends nothing and says why, on the box at fault", () => {
  fill("261", "100");
  send().fire("click");
  assert.deepEqual(sent, []);
  assert.equal(message().hidden, false);
  assert.equal(message().textContent, t("numfix.sys_range", { min: 60, max: 260 }));
  assert.equal(box("sys").getAttribute("aria-invalid"), "true");
  assert.equal(state(), "true");
});

test("a press with a box left empty says that both numbers are needed", () => {
  typeInto(box("sys"), "150");
  send().fire("click");
  assert.deepEqual(sent, []);
  assert.equal(message().textContent, HINDI["numfix.need_both"]);
});

test("Enter in a box of a switched-off panel sends nothing either, and is taken", () => {
  fill("150", "");
  const event = pressKey(box("dia"), "Enter");
  assert.equal(event.defaultPrevented, true);
  assert.deepEqual(sent, []);
  assert.equal(message().textContent, HINDI["numfix.need_both"]);
});

test("a switched-on Send sends the numbers as they stand, once per press", () => {
  fill("150", "100");
  send().fire("click");
  assert.deepEqual(sent, [{ sys: "150", dia: "100" }]);
  pressKey(box("dia"), "Enter");
  assert.equal(sent.length, 2);
});

test("syncSendGate gives the same answer as the panel's own check, for any button", () => {
  const button = doc.createElement("button");
  assert.equal(syncSendGate(button, BP_FIX, () => ({ sys: "150", dia: "100" })), true);
  assert.equal(button.getAttribute("aria-disabled"), "false");
  assert.equal(syncSendGate(button, BP_FIX, () => ({ sys: "150", dia: "" })), false);
  assert.equal(button.getAttribute("aria-disabled"), "true");
});

test("pressSend asks the page to send only what the check lets through", () => {
  const asked = [];
  const said = [];
  const run = (values) =>
    pressSend({
      spec: BP_FIX,
      values,
      onSend: (v) => asked.push(v),
      say: (text, field) => said.push({ text, field }),
      t,
    });
  run({ sys: "150", dia: "100" });
  run({ sys: "100", dia: "100" });
  assert.deepEqual(asked, [{ sys: "150", dia: "100" }]);
  assert.deepEqual(said, [{ text: HINDI["numfix.order"], field: "sys" }]);
});
