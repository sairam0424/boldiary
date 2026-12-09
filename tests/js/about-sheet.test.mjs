// The About sheet is a native <dialog>. The fake DOM of the app harness has no dialog, so these helpers are
// pure and take the dialog, the trigger and the result line as arguments; they are tried here with stubs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as pointer from "../../app/static/modules/about-pointer.js";
import * as sheet from "../../app/static/modules/about-sheet.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const { TITLE_ID, closeSheet, focusOn, onBackdropClick, onSheetClosed, openSheet, setResult } = sheet;
const { SETTLE_MS, onSheetPointerDown } = pointer;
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

// An open sheet with the log cleared, ready for a click. It was opened at time 0, long before the real clock
// that onBackdropClick reads by default, so the settle window of the first moments is over.
function opened() {
  const harness = rig();
  openSheet(harness.dialog, harness.trigger, () => 0);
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

const HINDI_LINE = "रोका गया: ब्राउज़र ने यह एक परीक्षण अनुरोध रोक दिया (connect-src)";
const ENGLISH_LINE = "Blocked: the browser refused this one test request";

// A real element of the fake DOM, so that the children setResult builds can be looked at.
function resultLine() {
  const doc = new FakeDocument();
  const line = doc.createElement("p");
  doc.body.append(line);
  return line;
}

test("setResult writes the Hindi sentence in a span, then its English line, and marks the line blocked or open", () => {
  const line = resultLine();
  setResult(line, HINDI_LINE, ENGLISH_LINE, "blocked");
  assert.equal(line.children.length, 2);
  const [hindi, english] = line.children;
  assert.equal(hindi.localName, "span");
  assert.equal(hindi.textContent, HINDI_LINE);
  assert.equal(english.localName, "small");
  assert.equal(english.getAttribute("class"), "gloss");
  assert.equal(english.getAttribute("lang"), "en");
  assert.equal(english.textContent, ENGLISH_LINE);
  assert.equal(line.getAttribute("data-kind"), "blocked");
  setResult(line, "रोका नहीं गया", "No refusal was seen", "open");
  assert.equal(line.children.length, 2, "the old verdict is replaced, never added to");
  assert.equal(line.children[0].textContent, "रोका नहीं गया");
  assert.equal(line.children[1].textContent, "No refusal was seen");
  assert.equal(line.getAttribute("data-kind"), "open");
});

test("a kind that is not blocked is never shown as blocked", () => {
  const line = resultLine();
  setResult(line, "x", "y", "whatever");
  assert.equal(line.getAttribute("data-kind"), "open");
  setResult(line, "x", "y", undefined);
  assert.equal(line.getAttribute("data-kind"), "open");
});

test("the result line is built with createElement and textContent: markup in a sentence stays text", () => {
  assert.equal(/innerHTML|outerHTML|insertAdjacentHTML|document\.write/.test(SOURCE), false);
  const line = resultLine();
  setResult(line, "<b>hi</b>", "<i>en</i>", "blocked");
  assert.equal(line.children.length, 2, "the angle brackets are text, not new elements");
  assert.equal(line.children[0].children.length, 0);
  assert.equal(line.children[1].children.length, 0);
  assert.equal(line.children[0].textContent, "<b>hi</b>");
  assert.equal(line.children[1].textContent, "<i>en</i>");
});

test("Esc is left to the dialog: there is no key handler, and nothing runs when the module is imported", () => {
  assert.deepEqual(Object.keys(sheet).sort(), [
    "TITLE_ID",
    "closeSheet",
    "focusOn",
    "onBackdropClick",
    "onSheetClosed",
    "openSheet",
    "setResult",
  ]);
  assert.equal(/keydown|keyup|keypress|Escape/.test(SOURCE), false);
  assert.equal(/\b(document|window|navigator)\b\./.test(SOURCE), false);
  assert.ok(SOURCE.split("\n").length - (SOURCE.endsWith("\n") ? 1 : 0) <= 60);
});

// ---- lane R74d2: the double click, the drag and the focus helper ----
const OUT = Object.freeze({ clientX: 10, clientY: 10 }); // outside BOX
const IN = Object.freeze({ clientX: 300, clientY: 200 }); // inside BOX
const POINTER_SOURCE = readFileSync(
  new URL("../../app/static/modules/about-pointer.js", import.meta.url),
  "utf8",
);

// A clock the test moves by hand; openSheet and onBackdropClick are given its `now`.
function handClock(start = 5000) {
  let t = start;
  return {
    now: () => t,
    advance: (ms) => {
      t += ms;
    },
  };
}

function openedAt(clock, name = "a") {
  const harness = rig(name);
  openSheet(harness.dialog, harness.trigger, clock.now);
  harness.log.length = 0;
  return harness;
}

test("a backdrop click 100 ms after the sheet opened does not close it, one 600 ms after does", () => {
  assert.equal(SETTLE_MS, 400);
  const clock = handClock();
  const { log, dialog } = openedAt(clock);
  clock.advance(100);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog, clock.now), false);
  assert.deepEqual(log, []);
  assert.equal(dialog.open, true);
  clock.advance(500);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog, clock.now), true);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
  assert.equal(dialog.open, false);
});

test("the settle window ends at 400 ms: 399 ms still holds the sheet, 400 ms lets the click close it", () => {
  for (const [elapsed, closes] of [[0, false], [399, false], [400, true], [401, true]]) {
    const clock = handClock();
    const { dialog } = openedAt(clock);
    clock.advance(elapsed);
    const result = onBackdropClick({ target: dialog, ...OUT }, dialog, clock.now);
    assert.equal(result, closes, `${elapsed} ms after the open`);
    assert.equal(dialog.open, !closes, `${elapsed} ms after the open`);
  }
});

test("the second click of a double click (detail 2 or more) never closes the sheet, however late", () => {
  for (const detail of [2, 3, 10]) {
    const clock = handClock();
    const { log, dialog } = openedAt(clock);
    clock.advance(5000);
    assert.equal(onBackdropClick({ target: dialog, detail, ...OUT }, dialog, clock.now), false, `detail ${detail}`);
    assert.deepEqual(log, [], `detail ${detail}`);
    assert.equal(dialog.open, true);
  }
  for (const extra of [{ detail: 1 }, { detail: 0 }, {}]) {
    const clock = handClock();
    const { dialog } = openedAt(clock);
    clock.advance(5000);
    assert.equal(onBackdropClick({ target: dialog, ...extra, ...OUT }, dialog, clock.now), true, JSON.stringify(extra));
  }
});

test("the open time is kept per dialog and starts again on every open", () => {
  const clock = handClock();
  const first = rig("a");
  const second = rig("b");
  openSheet(first.dialog, first.trigger, clock.now);
  clock.advance(1000);
  openSheet(second.dialog, second.trigger, clock.now);
  clock.advance(100);
  assert.equal(onBackdropClick({ target: second.dialog, ...OUT }, second.dialog, clock.now), false);
  assert.equal(onBackdropClick({ target: first.dialog, ...OUT }, first.dialog, clock.now), true);
  openSheet(first.dialog, first.trigger, clock.now);
  clock.advance(100);
  assert.equal(onBackdropClick({ target: first.dialog, ...OUT }, first.dialog, clock.now), false);
  clock.advance(300);
  assert.equal(onBackdropClick({ target: first.dialog, ...OUT }, first.dialog, clock.now), true);
});

test("a sheet that was never opened through openSheet has no open time, so only the point decides", () => {
  const { dialog } = rig();
  dialog.open = true;
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog, handClock().now), true);
});

test("a press inside the box whose click ends on the backdrop does not close the sheet", () => {
  const { log, dialog } = opened();
  onSheetPointerDown({ ...IN }, dialog);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog), false);
  assert.deepEqual(log, []);
  assert.equal(dialog.open, true);
});

test("a press on the backdrop with its click on the backdrop closes the sheet", () => {
  const { log, dialog } = opened();
  onSheetPointerDown({ ...OUT }, dialog);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog), true);
  assert.deepEqual(log, ["close a", "focus trigger a"]);
});

test("with no recorded press the point of the click still decides", () => {
  const closing = opened();
  assert.equal(onBackdropClick({ target: closing.dialog, ...OUT }, closing.dialog), true);
  const staying = opened();
  assert.equal(onBackdropClick({ target: staying.dialog, ...IN }, staying.dialog), false);
  assert.equal(staying.dialog.open, true);
});

test("a press with no usable point or box records nothing, so the point of the click decides", () => {
  for (const point of [{}, { clientX: NaN, clientY: 5 }, { clientX: 5 }, { clientX: "5", clientY: "5" }]) {
    const { dialog } = opened();
    onSheetPointerDown(point, dialog);
    assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog), true, JSON.stringify(point));
  }
  const { dialog } = opened();
  delete dialog.getBoundingClientRect;
  onSheetPointerDown({ ...IN }, dialog);
  dialog.getBoundingClientRect = () => ({ ...BOX });
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog), true, "a press with no box is not a press inside");
});

test("a press is used for one click only: the next click without a press of its own is judged by its point", () => {
  const { dialog, heading } = opened();
  onSheetPointerDown({ ...IN }, dialog);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog), false);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog), true);
  const other = opened();
  onSheetPointerDown({ ...IN }, other.dialog);
  assert.equal(onBackdropClick({ target: other.heading, ...OUT }, other.dialog), false);
  assert.equal(onBackdropClick({ target: other.dialog, ...OUT }, other.dialog), true, "a click on a child used the press up");
  assert.ok(heading);
});

test("the press is remembered per dialog", () => {
  const a = opened();
  const b = opened();
  onSheetPointerDown({ ...IN }, a.dialog);
  assert.equal(onBackdropClick({ target: b.dialog, ...OUT }, b.dialog), true, "b had no press of its own");
  assert.equal(onBackdropClick({ target: a.dialog, ...OUT }, a.dialog), false, "a pressed inside");
});

test("opening the sheet again forgets a press that was recorded before", () => {
  const clock = handClock();
  const { dialog, trigger } = openedAt(clock);
  onSheetPointerDown({ ...IN }, dialog);
  closeSheet(dialog);
  openSheet(dialog, trigger, clock.now);
  clock.advance(1000);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog, clock.now), true);
});

test("the press rule and the time rule both hold: a press outside does not beat the settle window or a double click", () => {
  const clock = handClock();
  const { dialog } = openedAt(clock);
  onSheetPointerDown({ ...OUT }, dialog);
  clock.advance(100);
  assert.equal(onBackdropClick({ target: dialog, ...OUT }, dialog, clock.now), false, "inside the window");
  clock.advance(1000);
  onSheetPointerDown({ ...OUT }, dialog);
  assert.equal(onBackdropClick({ target: dialog, detail: 2, ...OUT }, dialog, clock.now), false, "a double click");
  onSheetPointerDown({ ...OUT }, dialog);
  assert.equal(onBackdropClick({ target: dialog, detail: 1, ...OUT }, dialog, clock.now), true);
});

test("focusOn moves the focus without scrolling and ignores anything that cannot take it", () => {
  const seen = [];
  focusOn({ focus: (options) => seen.push(options) });
  assert.deepEqual(seen, [{ preventScroll: true }]);
  for (const nothing of [null, undefined, {}, { focus: "no" }]) focusOn(nothing);
});

test("about-pointer.js stays small and pure: at most 60 lines, no key handler, nothing at import", () => {
  assert.ok(POINTER_SOURCE.split("\n").length - (POINTER_SOURCE.endsWith("\n") ? 1 : 0) <= 60);
  assert.equal(/keydown|keyup|keypress|Escape/.test(POINTER_SOURCE), false);
  assert.equal(/\b(document|window|navigator)\b\./.test(POINTER_SOURCE), false);
  assert.deepEqual(Object.keys(pointer).sort(), [
    "SETTLE_MS",
    "clock",
    "isOutside",
    "isSettling",
    "markOpened",
    "onSheetPointerDown",
    "takePress",
  ]);
});
