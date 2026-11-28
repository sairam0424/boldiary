import assert from "node:assert/strict";
import { test } from "node:test";
import {
  createSaveAlert,
  createUnsavedGuard,
} from "../../app/static/modules/unsaved-draft.js";

function fakeWindow() {
  const listeners = new Map();
  return {
    listeners,
    addEventListener(type, fn) {
      listeners.set(type, [...(listeners.get(type) || []), fn]);
    },
    removeEventListener(type, fn) {
      listeners.set(
        type,
        (listeners.get(type) || []).filter((f) => f !== fn),
      );
    },
    count: (type) => (listeners.get(type) || []).length,
    fire(type) {
      const event = {
        type,
        defaultPrevented: false,
        returnValue: undefined,
        preventDefault() {
          this.defaultPrevented = true;
        },
      };
      for (const fn of listeners.get(type) || []) fn(event);
      return event;
    },
  };
}

test("while a draft is unsaved the page asks before it is closed or reloaded", () => {
  const win = fakeWindow();
  const guard = createUnsavedGuard(win);
  assert.equal(win.count("beforeunload"), 0);
  guard.sync(true);
  assert.equal(win.count("beforeunload"), 1);
  const event = win.fire("beforeunload");
  assert.equal(event.defaultPrevented, true);
  assert.equal(event.returnValue, "");
});

test("once the draft is saved or cancelled the page may close without asking", () => {
  const win = fakeWindow();
  const guard = createUnsavedGuard(win);
  guard.sync(true);
  guard.sync(false);
  assert.equal(win.count("beforeunload"), 0);
  assert.equal(win.fire("beforeunload").defaultPrevented, false);
});

test("syncing the same state twice adds and removes nothing twice", () => {
  const win = fakeWindow();
  const guard = createUnsavedGuard(win);
  guard.sync(true);
  guard.sync(true);
  assert.equal(win.count("beforeunload"), 1);
  guard.sync(false);
  guard.sync(false);
  assert.equal(win.count("beforeunload"), 0);
  guard.sync(true);
  assert.equal(win.count("beforeunload"), 1);
});

test("a failed save shows its message and keeps it until the draft is edited or saved", () => {
  const shown = [];
  const alert = createSaveAlert({
    show: () => shown.push("show"),
    clear: () => shown.push("clear"),
  });
  alert.clear();
  assert.deepEqual(shown, []);
  alert.fail();
  assert.equal(alert.active, true);
  assert.deepEqual(shown, ["show"]);
  alert.fail();
  assert.deepEqual(shown, ["show", "show"]);
  alert.clear();
  alert.clear();
  assert.equal(alert.active, false);
  assert.deepEqual(shown, ["show", "show", "clear"]);
});
