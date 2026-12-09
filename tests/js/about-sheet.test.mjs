// The About sheet is a native <dialog>. The fake DOM of the app harness has no dialog, so these helpers are
// pure and take the dialog, the trigger and the result line as arguments; they are tried here with stubs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as sheet from "../../app/static/modules/about-sheet.js";

const { TITLE_ID, closeSheet, onBackdropClick, onSheetClosed, openSheet, setResult } = sheet;
const SOURCE = readFileSync(
  new URL("../../app/static/modules/about-sheet.js", import.meta.url),
  "utf8",
);

function rig(name = "a") {
  const log = [];
  const focusable = (label) => ({ label, focus: () => log.push(`focus ${label}`) });
  const heading = focusable(`heading ${name}`);
  const trigger = focusable(`trigger ${name}`);
  const dialog = {
    open: false,
    asked: [],
    showModal() {
      this.open = true;
      log.push(`showModal ${name}`);
    },
    close() {
      this.open = false;
      log.push(`close ${name}`);
    },
    querySelector(selector) {
      this.asked.push(selector);
      return selector === `#${TITLE_ID}` ? heading : null;
    },
  };
  return { log, dialog, heading, trigger };
}

test("the heading that takes the focus is the one with the id about-title", () => {
  assert.equal(TITLE_ID, "about-title");
});

test("openSheet shows the dialog as a modal and then moves the focus to the heading", () => {
  const { log, dialog } = rig();
  openSheet(dialog, { focus() {} });
  assert.deepEqual(log, ["showModal a", "focus heading a"]);
  assert.deepEqual(dialog.asked, ["#about-title"]);
  assert.equal(dialog.open, true);
});

test("openSheet on a dialog that is already open does not show it twice but still focuses the heading", () => {
  const { log, dialog } = rig();
  dialog.open = true;
  openSheet(dialog, { focus() {} });
  assert.deepEqual(log, ["focus heading a"]);
});

test("openSheet copes with a dialog that has no heading", () => {
  const { log, dialog } = rig();
  dialog.querySelector = () => null;
  openSheet(dialog, { focus() {} });
  assert.deepEqual(log, ["showModal a"]);
});

test("closeSheet closes the dialog and returns the focus to the trigger that opened it", () => {
  const { log, dialog, trigger } = rig();
  openSheet(dialog, trigger);
  log.length = 0;
  closeSheet(dialog);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
  assert.equal(dialog.open, false);
});

test("closeSheet on a dialog that is not open closes nothing and still returns the focus", () => {
  const { log, dialog, trigger } = rig();
  openSheet(dialog, trigger);
  dialog.open = false;
  log.length = 0;
  closeSheet(dialog);
  assert.deepEqual(log, ["focus trigger a"]);
});

test("closeSheet on a dialog that was never opened is harmless", () => {
  const { log, dialog } = rig();
  closeSheet(dialog);
  assert.deepEqual(log, []);
});

test("two dialogs remember their own triggers", () => {
  const first = rig("a");
  const second = rig("b");
  openSheet(first.dialog, first.trigger);
  openSheet(second.dialog, second.trigger);
  closeSheet(first.dialog);
  closeSheet(second.dialog);
  assert.deepEqual(first.log.slice(-2), ["close a", "focus trigger a"]);
  assert.deepEqual(second.log.slice(-2), ["close b", "focus trigger b"]);
});

test("the trigger of the latest open is the one that gets the focus back", () => {
  const { log, dialog, trigger } = rig();
  const other = { focus: () => log.push("focus other") };
  openSheet(dialog, other);
  closeSheet(dialog);
  openSheet(dialog, trigger);
  log.length = 0;
  closeSheet(dialog);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
});

test("a backdrop click is a click whose target is the dialog itself, and it closes the sheet", () => {
  const { log, dialog, trigger } = rig();
  openSheet(dialog, trigger);
  log.length = 0;
  assert.equal(onBackdropClick({ target: dialog }, dialog), true);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
});

test("a click on anything inside the dialog never closes it", () => {
  const { log, dialog, trigger, heading } = rig();
  openSheet(dialog, trigger);
  log.length = 0;
  assert.equal(onBackdropClick({ target: heading }, dialog), false);
  assert.equal(onBackdropClick({ target: { label: "button" } }, dialog), false);
  assert.equal(onBackdropClick({ target: null }, dialog), false);
  assert.deepEqual(log, []);
  assert.equal(dialog.open, true);
});

test("the native close event, which Esc and every other close raise, returns the focus to the trigger", () => {
  const { log, trigger } = rig();
  onSheetClosed(trigger);
  assert.deepEqual(log, ["focus trigger a"]);
  assert.doesNotThrow(() => onSheetClosed(null));
  assert.doesNotThrow(() => onSheetClosed(undefined));
});

test("setResult writes the text and marks the line blocked or open", () => {
  const line = {
    textContent: "",
    attributes: new Map(),
    setAttribute(name, value) {
      this.attributes.set(name, value);
    },
  };
  setResult(line, "रोका गया", "blocked");
  assert.equal(line.textContent, "रोका गया");
  assert.equal(line.attributes.get("data-kind"), "blocked");
  setResult(line, "रोका नहीं गया", "open");
  assert.equal(line.textContent, "रोका नहीं गया");
  assert.equal(line.attributes.get("data-kind"), "open");
});

test("a kind that is not blocked is never shown as blocked", () => {
  const line = { textContent: "", setAttribute(name, value) { this[name] = value; } };
  setResult(line, "x", "whatever");
  assert.equal(line["data-kind"], "open");
  setResult(line, "x", undefined);
  assert.equal(line["data-kind"], "open");
});

test("Esc is left to the dialog: there is no key handler, and nothing runs when the module is imported", () => {
  assert.deepEqual(Object.keys(sheet).sort(), [
    "TITLE_ID",
    "closeSheet",
    "onBackdropClick",
    "onSheetClosed",
    "openSheet",
    "setResult",
  ]);
  assert.equal(/keydown|keyup|keypress|Escape/.test(SOURCE), false);
  assert.equal(/\b(document|window|navigator)\b\./.test(SOURCE), false);
  assert.ok(SOURCE.split("\n").length - (SOURCE.endsWith("\n") ? 1 : 0) <= 60);
});
