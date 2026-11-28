import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { focusFallbacks } from "../../app/static/modules/focus-plan.js";
import { focusHousehold, hideRecord, setControls } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const el = (id) => doc.getElementById(id);
const focusedId = () => doc.activeElement.id || doc.activeElement.localName;
const CONTROLS = {
  play: true,
  stop: false,
  confirm: true,
  correct: true,
  sample: false,
  sampleStart: true,
  pill: false,
  hint: "",
};

function openCard({ micEnabled = true } = {}) {
  el("record-card").hidden = false;
  el("mic-button").disabled = !micEnabled;
  el("sample-button").disabled = false;
  setControls({ ...CONTROLS, stop: true });
}

test("the fallbacks are the record heading while the record shows, then the mic, then the typed box", () => {
  assert.deepEqual(focusFallbacks({ recordVisible: true }), ["record-heading", "mic-button", "typed-input"]);
  assert.deepEqual(focusFallbacks({ recordVisible: false }), ["mic-button", "typed-input"]);
});

test("hiding the Stop button that has the focus moves the focus to the record heading", () => {
  openCard();
  el("stop-button").focus();
  assert.equal(focusedId(), "stop-button");
  setControls(CONTROLS);
  assert.equal(el("stop-button").hidden, true);
  assert.equal(focusedId(), "record-heading");
});

test("hiding a button that does not have the focus leaves the focus where it is", () => {
  openCard();
  el("typed-input").focus();
  setControls(CONTROLS);
  assert.equal(focusedId(), "typed-input");
  el("confirm-button").focus();
  setControls({ ...CONTROLS, stop: false });
  assert.equal(focusedId(), "confirm-button");
});

test("when nothing had the focus, nothing is given it", () => {
  openCard();
  setControls(CONTROLS);
  assert.equal(focusedId(), "body");
});

test("hiding the record while a button in it has the focus moves the focus to the mic button", () => {
  openCard();
  el("confirm-button").focus();
  hideRecord();
  assert.equal(el("record-card").hidden, true);
  assert.equal(focusedId(), "mic-button");
});

test("with the mic off, the focus goes to the typed box instead", () => {
  openCard({ micEnabled: false });
  el("cancel-draft").focus();
  hideRecord();
  assert.equal(focusedId(), "typed-input");
});

test("hiding the record leaves a focus that was outside it alone", () => {
  openCard();
  el("typed-input").focus();
  hideRecord();
  assert.equal(focusedId(), "typed-input");
});

test("focusHousehold puts the focus on the button of that household", () => {
  const list = el("household-list").querySelector("ul");
  for (const id of ["B03", "B07"]) {
    const item = doc.createElement("li");
    item.dataset.id = id;
    item.setAttribute("data-id", id);
    const button = doc.createElement("button");
    item.append(button);
    list.append(item);
  }
  const holder = () => doc.activeElement.closest("li")?.dataset.id ?? focusedId();
  focusHousehold("B07");
  assert.equal(holder(), "B07");
  focusHousehold("B99");
  assert.equal(holder(), "B07", "an unknown household changes nothing");
});

test("switching the typed button off while it has the focus moves the focus to the typed box", async () => {
  const { setTypedBox } = await import("../../app/static/modules/ui.js");
  const { typedBoxView } = await import("../../app/static/modules/typed-box.js");
  const t = (key) => key;
  setTypedBox(typedBoxView({ hasDraft: false, busy: false }), t);
  el("typed-submit").focus();
  assert.equal(focusedId(), "typed-submit");
  setTypedBox(typedBoxView({ hasDraft: false, busy: true }), t);
  assert.equal(el("typed-submit").disabled, true);
  assert.equal(focusedId(), "typed-input");
  setTypedBox(typedBoxView({ hasDraft: false, busy: false }), t);
  assert.equal(focusedId(), "typed-input", "turning it on again takes nothing from the box");
});
