// The About sheet's one live test: the page tries to send one request to an address that cannot exist and the
// browser's own policy is expected to refuse it before it leaves. The module is pure, so the document, the
// fetch and the timer are all handed in here; nothing in this file touches a network or a browser.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { PROBE_URL, probeSend } from "../../app/static/modules/send-probe.js";

const SOURCE = readFileSync(
  new URL("../../app/static/modules/send-probe.js", import.meta.url),
  "utf8",
);
const EVENT = "securitypolicyviolation";

function fakeDoc() {
  const live = [];
  const doc = {
    added: [],
    removed: [],
    live,
    addEventListener(type, handler, options) {
      doc.added.push({ type, handler, options });
      live.push({ type, handler });
    },
    removeEventListener(type, handler) {
      doc.removed.push({ type, handler });
      const at = live.findIndex((l) => l.type === type && l.handler === handler);
      if (at >= 0) live.splice(at, 1);
    },
    dispatch(event) {
      for (const l of [...live]) if (l.type === EVENT) l.handler(event);
    },
  };
  return doc;
}

function fakeTimers() {
  const pending = new Map();
  const cleared = [];
  let next = 1;
  return {
    pending,
    cleared,
    setTimer(fn, ms) {
      const id = next++;
      pending.set(id, { fn, ms });
      return id;
    },
    clearTimer(id) {
      cleared.push(id);
      pending.delete(id);
    },
    fire() {
      for (const [id, { fn }] of [...pending]) {
        pending.delete(id);
        fn();
      }
    },
  };
}

const rejecting = () => Promise.reject(new TypeError("Failed to fetch"));

function rig(fetchImpl = rejecting) {
  const doc = fakeDoc();
  const timers = fakeTimers();
  const calls = [];
  const run = (extra = {}) =>
    probeSend({
      doc,
      fetchImpl: (...args) => {
        calls.push(args);
        return fetchImpl(...args);
      },
      setTimer: timers.setTimer,
      clearTimer: timers.clearTimer,
      ...extra,
    });
  return { doc, timers, calls, run };
}

async function withoutUnhandledRejection(body) {
  const seen = [];
  const note = (reason) => seen.push(reason);
  process.on("unhandledRejection", note);
  try {
    await body();
    await new Promise((resolve) => setImmediate(resolve));
  } finally {
    process.off("unhandledRejection", note);
  }
  assert.deepEqual(seen, []);
}

test("the probe address is the one literal, written in full", () => {
  assert.equal(PROBE_URL, "https://offline-check.invalid/");
  assert.equal(SOURCE.split(PROBE_URL).length - 1, 1);
});

test("a policy violation event makes the verdict blocked, with its directive", async () => {
  const { doc, run } = rig();
  const verdict = run();
  doc.dispatch({ effectiveDirective: "connect-src" });
  assert.deepEqual(await verdict, { blocked: true, directive: "connect-src" });
});

test("no event inside the wait makes the verdict not blocked", async () => {
  const { timers, run } = rig();
  const verdict = run();
  timers.fire();
  assert.deepEqual(await verdict, { blocked: false });
});

test("the wait is 800 ms unless a caller says otherwise", () => {
  const first = rig();
  first.run();
  assert.deepEqual([...first.timers.pending.values()].map((t) => t.ms), [800]);
  const second = rig();
  second.run({ timeoutMs: 250 });
  assert.deepEqual([...second.timers.pending.values()].map((t) => t.ms), [250]);
});

test("a rejected fetch without an event is not blocked, throws nothing and leaves nothing unhandled", async () => {
  await withoutUnhandledRejection(async () => {
    const { timers, run } = rig(rejecting);
    const verdict = run();
    await new Promise((resolve) => setImmediate(resolve));
    timers.fire();
    assert.deepEqual(await verdict, { blocked: false });
  });
});

test("a rejected fetch with an event is blocked", async () => {
  await withoutUnhandledRejection(async () => {
    const harness = rig();
    const fetchImpl = () => {
      queueMicrotask(() => harness.doc.dispatch({ effectiveDirective: "connect-src" }));
      return rejecting();
    };
    const verdict = probeSend({
      doc: harness.doc,
      fetchImpl,
      setTimer: harness.timers.setTimer,
      clearTimer: harness.timers.clearTimer,
    });
    assert.deepEqual(await verdict, { blocked: true, directive: "connect-src" });
  });
});

test("a fetch that throws at once is also a verdict, never an exception", async () => {
  const { timers, run } = rig(() => {
    throw new TypeError("no network stack");
  });
  const verdict = run();
  timers.fire();
  assert.deepEqual(await verdict, { blocked: false });
});

test("the listener is removed and the timer cleared in every case", async () => {
  const withEvent = rig();
  const a = withEvent.run();
  withEvent.doc.dispatch({ effectiveDirective: "connect-src" });
  await a;
  const withTimeout = rig();
  const b = withTimeout.run();
  withTimeout.timers.fire();
  await b;
  const withThrow = rig(() => {
    throw new Error("boom");
  });
  const c = withThrow.run();
  withThrow.timers.fire();
  await c;
  for (const { doc, timers } of [withEvent, withTimeout, withThrow]) {
    assert.equal(doc.added.length, 1);
    assert.equal(doc.added[0].type, EVENT);
    assert.deepEqual(doc.removed, [{ type: EVENT, handler: doc.added[0].handler }]);
    assert.equal(doc.live.length, 0);
    assert.equal(timers.pending.size, 0);
  }
  assert.equal(withEvent.timers.cleared.length, 1);
});

test("an event that arrives after the verdict changes nothing", async () => {
  const { doc, timers, run } = rig();
  const verdict = run();
  timers.fire();
  assert.deepEqual(await verdict, { blocked: false });
  doc.dispatch({ effectiveDirective: "connect-src" });
  assert.deepEqual(await verdict, { blocked: false });
  assert.equal(doc.live.length, 0);
});

test("a second call is independent of the first", async () => {
  const { doc, timers, run } = rig();
  const first = run();
  timers.fire();
  assert.deepEqual(await first, { blocked: false });
  const second = run();
  doc.dispatch({ effectiveDirective: "default-src" });
  assert.deepEqual(await second, { blocked: true, directive: "default-src" });
  assert.equal(doc.added.length, 2);
  assert.notEqual(doc.added[0].handler, doc.added[1].handler);
  assert.equal(doc.live.length, 0);
});

test("the request carries exactly the fixed options and no body", () => {
  const { calls, run } = rig();
  run();
  assert.equal(calls.length, 1);
  const [url, options, ...rest] = calls[0];
  assert.equal(url, PROBE_URL);
  assert.deepEqual(rest, []);
  assert.deepEqual(options, {
    mode: "no-cors",
    credentials: "omit",
    referrerPolicy: "no-referrer",
    cache: "no-store",
  });
  assert.equal("body" in options, false);
  assert.equal("method" in options, false);
});

test("the module is small and does nothing when it is imported", () => {
  assert.ok(SOURCE.split("\n").length - (SOURCE.endsWith("\n") ? 1 : 0) <= 60);
  assert.equal(/\b(document|window|navigator)\b\./.test(SOURCE), false);
});
