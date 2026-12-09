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
// The box of every stub dialog: 400 wide, 300 high. Anything inside it (padding, border, gaps) is the dialog.
const BOX = { left: 100, top: 50, right: 500, bottom: 350 };

function rig(name = "a") {
  const log = [];
  const focusOptions = [];
  const focusable = (label) => ({
    label,
    focus: (options) => {
      log.push(`focus ${label}`);
      focusOptions.push(options);
    },
  });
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
    getBoundingClientRect() {
      return { ...BOX };
    },
    querySelector(selector) {
      this.asked.push(selector);
      return selector === `#${TITLE_ID}` ? heading : null;
    },
  };
  return { log, focusOptions, dialog, heading, trigger };
}

// An open sheet with the log cleared, ready for a click.
function opened() {
  const harness = rig();
  openSheet(harness.dialog, harness.trigger);
  harness.log.length = 0;
  return harness;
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

test("every focus move asks not to scroll, like every other focus call of the page", () => {
  const { focusOptions, dialog, trigger } = rig();
  openSheet(dialog, trigger);
  closeSheet(dialog);
  onSheetClosed(trigger);
  assert.equal(focusOptions.length, 3);
  for (const options of focusOptions) assert.deepEqual(options, { preventScroll: true });
});

test("closeSheet closes the dialog and returns the focus to the trigger that opened it", () => {
  const { log, dialog, trigger } = rig();
  openSheet(dialog, trigger);
  log.length = 0;
  closeSheet(dialog);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
  assert.equal(dialog.open, false);
});

test("closeSheet on a dialog that is not open does nothing and does not move the focus", () => {
  const { log, dialog, trigger } = rig();
  openSheet(dialog, trigger);
  dialog.open = false;
  log.length = 0;
  closeSheet(dialog);
  assert.deepEqual(log, []);
});

test("closeSheet is idempotent: the second call closes nothing and refocuses nothing", () => {
  const { log, dialog, trigger } = opened();
  closeSheet(dialog);
  closeSheet(dialog);
  closeSheet(dialog);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
  assert.equal(log.filter((line) => line === "focus trigger a").length, 1);
  assert.equal(dialog.open, false);
  assert.ok(trigger);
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

test("a click on the dialog itself and outside its box is a backdrop click, and it closes the sheet", () => {
  const { log, dialog } = opened();
  assert.equal(onBackdropClick({ target: dialog, clientX: 10, clientY: 10 }, dialog), true);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
  assert.equal(dialog.open, false);
});

test("a click outside the box closes the sheet from every side of the box", () => {
  const sides = {
    left: [BOX.left - 1, 200],
    right: [BOX.right + 1, 200],
    top: [300, BOX.top - 1],
    bottom: [300, BOX.bottom + 1],
    "far corner": [0, 0],
    "other corner": [1900, 1000],
  };
  for (const [side, [clientX, clientY]] of Object.entries(sides)) {
    const { log, dialog } = opened();
    assert.equal(onBackdropClick({ target: dialog, clientX, clientY }, dialog), true, side);
    assert.deepEqual(log, ["close a", "focus trigger a"], side);
  }
});

test("a click whose target is the dialog but whose point is inside its box is padding, not the backdrop", () => {
  const points = {
    "the padding at the top left": [BOX.left + 4, BOX.top + 4],
    "the middle of the box": [300, 200],
    "the gap between two children": [320, 140],
    "the bottom right corner": [BOX.right - 2, BOX.bottom - 2],
    "the left edge itself": [BOX.left, 200],
    "the right edge itself": [BOX.right, 200],
    "the top edge itself": [300, BOX.top],
    "the bottom edge itself": [300, BOX.bottom],
  };
  for (const [where, [clientX, clientY]] of Object.entries(points)) {
    const { log, dialog } = opened();
    assert.equal(onBackdropClick({ target: dialog, clientX, clientY }, dialog), false, where);
    assert.deepEqual(log, [], where);
    assert.equal(dialog.open, true, where);
  }
});

test("a dialog that cannot give its box is never closed by a click", () => {
  for (const rect of [undefined, () => null, () => ({}), () => ({ left: NaN, right: NaN })]) {
    const { log, dialog } = opened();
    if (rect === undefined) delete dialog.getBoundingClientRect;
    else dialog.getBoundingClientRect = rect;
    assert.equal(onBackdropClick({ target: dialog, clientX: 10, clientY: 10 }, dialog), false);
    assert.deepEqual(log, []);
    assert.equal(dialog.open, true);
  }
});

test("a click without a usable point never closes the sheet", () => {
  const events = [
    { target: undefined },
    { clientX: 10 },
    { clientY: 10 },
    { clientX: NaN, clientY: 10 },
    { clientX: 10, clientY: Infinity },
    { clientX: -Infinity, clientY: 10 },
    { clientX: "10", clientY: "10" },
    { clientX: null, clientY: null },
  ];
  for (const extra of events) {
    const { log, dialog } = opened();
    const event = { ...extra, target: dialog };
    assert.equal(onBackdropClick(event, dialog), false, JSON.stringify(extra));
    assert.deepEqual(log, [], JSON.stringify(extra));
    assert.equal(dialog.open, true);
  }
});

test("a click on anything inside the dialog never closes it, wherever the point is", () => {
  const { log, dialog, heading } = opened();
  const outside = { clientX: 0, clientY: 0 };
  assert.equal(onBackdropClick({ target: heading, ...outside }, dialog), false);
  assert.equal(onBackdropClick({ target: { label: "button" }, ...outside }, dialog), false);
  assert.equal(onBackdropClick({ target: null, ...outside }, dialog), false);
  assert.equal(onBackdropClick({ target: heading, clientX: 300, clientY: 200 }, dialog), false);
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
