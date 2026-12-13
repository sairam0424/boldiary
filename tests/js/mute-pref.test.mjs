// The mute choice is kept for the life of the tab (sessionStorage), never longer: a phone may discard a
// background tab and reload it, and the read-back must then stay as quiet as she left it, while a new visit
// in a new tab starts with the voice on. Tried here with fake storage, including storage that throws.
import assert from "node:assert/strict";
import { test } from "node:test";
import { MUTE_KEY, readMuted, saveMuted, sessionStorageOf } from "../../app/static/modules/mute-pref.js";

function fakeStorage(initial = {}) {
  const items = new Map(Object.entries(initial));
  return {
    items,
    getItem: (key) => (items.has(key) ? items.get(key) : null),
    setItem: (key, value) => items.set(key, String(value)),
    removeItem: (key) => items.delete(key),
  };
}

const blocked = () => {
  throw new DOMException("storage is blocked", "SecurityError");
};
const throwingStorage = () => ({ getItem: blocked, setItem: blocked, removeItem: blocked });

test("the key is bd-muted", () => {
  assert.equal(MUTE_KEY, "bd-muted");
});

test("sessionStorageOf gives the storage of the window it is given, and null when there is none", () => {
  const storage = fakeStorage();
  assert.equal(sessionStorageOf({ sessionStorage: storage }), storage);
  assert.equal(sessionStorageOf({}), null);
  assert.equal(sessionStorageOf({ sessionStorage: null }), null);
  assert.equal(sessionStorageOf(undefined), null);
});

test("sessionStorageOf reads the window it is given, never a global of the same name", () => {
  const had = Object.getOwnPropertyDescriptor(globalThis, "sessionStorage");
  Object.defineProperty(globalThis, "sessionStorage", { value: fakeStorage({ [MUTE_KEY]: "1" }), configurable: true, writable: true });
  try {
    assert.equal(sessionStorageOf({}), null, "the bare global leaked in");
  } finally {
    if (had) Object.defineProperty(globalThis, "sessionStorage", had);
    else delete globalThis.sessionStorage;
  }
});

test("sessionStorageOf is null when reaching the storage throws", () => {
  const win = {
    get sessionStorage() {
      throw new DOMException("storage is blocked", "SecurityError");
    },
  };
  assert.equal(sessionStorageOf(win), null);
});

test("readMuted is true only for the stored one", () => {
  assert.equal(readMuted(fakeStorage({ [MUTE_KEY]: "1" })), true);
  for (const value of ["0", "true", "yes", "", " 1", "11"]) {
    assert.equal(readMuted(fakeStorage({ [MUTE_KEY]: value })), false, `"${value}" is not a mute`);
  }
  assert.equal(readMuted(fakeStorage()), false);
  assert.equal(readMuted(fakeStorage({ other: "1" })), false);
});

test("readMuted is false when there is no storage or reading it throws", () => {
  assert.equal(readMuted(null), false);
  assert.equal(readMuted(undefined), false);
  assert.equal(readMuted(throwingStorage()), false);
});

test("saveMuted stores 1 for muted and removes the key for unmuted", () => {
  const storage = fakeStorage();
  assert.equal(saveMuted(storage, true), true);
  assert.equal(storage.items.get(MUTE_KEY), "1");
  assert.equal(readMuted(storage), true);
  assert.equal(saveMuted(storage, false), true);
  assert.equal(storage.items.has(MUTE_KEY), false, "unmuted leaves no key behind");
  assert.equal(readMuted(storage), false);
});

test("saveMuted touches only its own key", () => {
  const storage = fakeStorage({ other: "keep" });
  saveMuted(storage, true);
  saveMuted(storage, false);
  assert.deepEqual([...storage.items], [["other", "keep"]]);
});

test("saveMuted never throws: with no storage, or storage that throws, the choice just holds for this page", () => {
  assert.equal(saveMuted(null, true), false);
  assert.equal(saveMuted(undefined, false), false);
  assert.equal(saveMuted(throwingStorage(), true), false);
  assert.equal(saveMuted(throwingStorage(), false), false);
});
