// The tail of a double tap on a button that closes the About sheet (lane R75c2). closeSheet runs inside the first
// click, so the second click lands on whatever is under the pointer once the modal is gone. swallowDoubleClicks
// puts ONE capture-phase `click` listener on the document for a short while and eats the clicks of that window.
// The document, the clock and the timer are stubs: nothing here is a browser.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { SWALLOW_MS, swallowDoubleClicks } from "../../app/static/modules/about-swallow.js";

const SOURCE = readFileSync(new URL("../../app/static/modules/about-swallow.js", import.meta.url), "utf8");

function rig() {
  const added = [];
  const removed = [];
  const live = new Set();
  const doc = {
    addEventListener(type, handler, capture) {
      added.push({ type, capture });
      live.add(handler);
    },
    removeEventListener(type, handler, capture) {
      removed.push({ type, capture });
      live.delete(handler);
    },
  };
  const clock = { t: 1_000_000 };
  const timers = [];
  const cleared = [];
  const setTimer = (fn, ms) => {
    timers.push({ fn, ms });
    return timers.length;
  };
  const clearTimer = (handle) => cleared.push(handle);
  const install = (ms) => swallowDoubleClicks(doc, ms, () => clock.t, setTimer, clearTimer);
  // A click reaches every listener that is still on the document; the result says whether it was eaten.
  const click = (detail) => {
    const event = {
      type: "click",
      detail,
      stopped: false,
      prevented: false,
      stopPropagation() {
        this.stopped = true;
      },
      preventDefault() {
        this.prevented = true;
      },
    };
    for (const handler of [...live]) handler(event);
    return event;
  };
  return { added, removed, live, clock, timers, cleared, install, click };
}

test("it puts one capture-phase click listener on the document and one timer of 500 ms", () => {
  const r = rig();
  r.install();
  assert.equal(SWALLOW_MS, 500);
  assert.deepEqual(r.added, [{ type: "click", capture: true }]);
  assert.equal(r.live.size, 1);
  assert.deepEqual(r.timers.map((t) => t.ms), [500]);
});

test("the second click of a double tap (detail 2) right after the pick is swallowed", () => {
  const r = rig();
  r.install();
  const event = r.click(2);
  assert.equal(event.stopped, true);
  assert.equal(event.prevented, true);
});

test("a click 100 ms after the install is swallowed, one 600 ms after is not", () => {
  const r = rig();
  r.install();
  r.clock.t += 100;
  const early = r.click(1);
  assert.deepEqual([early.stopped, early.prevented], [true, true]);
  r.clock.t += 500; // 600 ms after the install
  const late = r.click(1);
  assert.deepEqual([late.stopped, late.prevented], [false, false]);
});

test("a click at 600 ms with the timer not yet fired lets go of the listener and the timer", () => {
  const r = rig();
  r.install();
  r.clock.t += 600;
  r.click(1);
  assert.equal(r.live.size, 0, "the late click removed the listener");
  assert.deepEqual(r.removed, [{ type: "click", capture: true }]);
  assert.deepEqual(r.cleared, [1], "and cancelled the timer it no longer needs");
});

test("a click of a series (detail 2) that arrives after the window is the last one swallowed", () => {
  const r = rig();
  r.install();
  r.clock.t += 600;
  const event = r.click(2);
  assert.deepEqual([event.stopped, event.prevented], [true, true]);
  assert.equal(r.live.size, 0, "and the listener is gone after it");
});

test("the timer removes the listener: nothing is left on the document and later clicks pass", () => {
  const r = rig();
  r.install();
  r.timers[0].fn();
  assert.equal(r.live.size, 0);
  assert.deepEqual(r.removed, [{ type: "click", capture: true }]);
  const event = r.click(2);
  assert.deepEqual([event.stopped, event.prevented], [false, false]);
});

test("calling it twice installs one listener and one timer; after the release it can be armed again", () => {
  const r = rig();
  r.install();
  r.install();
  assert.equal(r.added.length, 1);
  assert.equal(r.timers.length, 1);
  r.timers[0].fn();
  r.install();
  assert.equal(r.added.length, 2, "armed again after the first window ended");
  assert.equal(r.live.size, 1);
});

test("a click on the page before any pick is never swallowed", () => {
  const r = rig();
  for (const detail of [0, 1, 2, 3]) {
    const event = r.click(detail);
    assert.deepEqual([event.stopped, event.prevented], [false, false], `detail ${detail}`);
  }
  assert.deepEqual(r.added, []);
});

test("two documents each keep their own listener and timer: the release of one leaves the other armed", () => {
  const a = rig();
  const b = rig();
  a.install();
  b.install();
  assert.deepEqual([a.live.size, b.live.size], [1, 1]);
  assert.deepEqual([a.timers.length, b.timers.length], [1, 1]);
  a.timers[0].fn();
  assert.deepEqual([a.live.size, b.live.size], [0, 1], "a's timer released a's listener only");
  const eaten = b.click(2);
  assert.deepEqual([eaten.stopped, eaten.prevented], [true, true], "b still eats its series");
  const passed = a.click(2);
  assert.deepEqual([passed.stopped, passed.prevented], [false, false], "a lets everything through again");
  b.install();
  assert.equal(b.added.length, 1, "b, still armed, installs nothing a second time");
});

test("the window is a parameter: with 200 ms a click at 250 ms passes", () => {
  const r = rig();
  r.install(200);
  assert.deepEqual(r.timers.map((t) => t.ms), [200]);
  r.clock.t += 150;
  assert.equal(r.click(1).stopped, true);
  r.clock.t += 100;
  assert.equal(r.click(1).stopped, false);
});

test("the source keeps to the rules: nothing at import time, no key handler, at most 60 lines", () => {
  const lines = SOURCE.split("\n").length - 1;
  assert.ok(lines <= 60, `${lines} lines`);
  assert.ok(!/keydown|keyup|keypress/.test(SOURCE), "no key handler");
  assert.ok(!/^(?!export|import|\/\/|const|let|function|\}|\)|\s|$)/m.test(SOURCE), "only declarations at the top level");
});
