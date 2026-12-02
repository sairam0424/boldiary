// While a save has failed the bar shows one green button, the retry, and Save is not drawn (the style sheet puts
// it away). A keyboard or a screen reader that was on Save when the save failed would be left on a button that
// is gone, so the focus goes to the retry. Focus anywhere else is left where it is.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { followSaveToRetry } from "../../app/static/modules/retry-focus.js";
import { showCardAlert } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const FAILED = HINDI["save.failed"];

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
  doc.getElementById("record-card").hidden = false;
  doc.getElementById("confirm-button").hidden = false;
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.scrollY;
});

const focusedId = () => doc.activeElement.id;
const confirm = () => doc.getElementById("confirm-button");

test("a failed save moves the focus from Save to the retry button", () => {
  confirm().focus();
  assert.equal(focusedId(), "confirm-button");
  showCardAlert(FAILED, "error");
  assert.equal(focusedId(), "save-retry");
});

test("a failed save leaves the focus alone when it was somewhere else", () => {
  doc.getElementById("typed-input").focus();
  showCardAlert(FAILED, "error");
  assert.equal(focusedId(), "typed-input");
});

test("a warning (a refused save) does not move the focus: Save is still drawn", () => {
  confirm().focus();
  showCardAlert(HINDI["field.required"], "warn");
  assert.equal(focusedId(), "confirm-button");
});

test("the retry that is pressed again keeps the focus it has", () => {
  confirm().focus();
  showCardAlert(FAILED, "error");
  showCardAlert(FAILED, "error");
  assert.equal(focusedId(), "save-retry");
});

test("followSaveToRetry does nothing on a page that has no retry button", () => {
  doc.getElementById("save-retry").remove?.();
  const bare = { activeElement: null, getElementById: () => null };
  assert.doesNotThrow(() => followSaveToRetry(bare));
});
