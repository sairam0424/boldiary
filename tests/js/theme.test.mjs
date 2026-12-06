// Dark mode is opt-in: light is the default for everyone, whatever the system prefers. The saved choice is read
// by a classic script in the head (before the style sheet, so there is no flash) and by modules/theme.js, which
// also flips it. Both are tried here with fake storage, a fake <html> and a fake button.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  THEME_KEY,
  applyTheme,
  bindThemeToggle,
  currentTheme,
  readTheme,
  saveTheme,
  storageOf,
  toggleTheme,
} from "../../app/static/modules/theme.js";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const INIT = read("../../app/static/theme-init.js");
const MODULE = read("../../app/static/modules/theme.js");
const lines = (text) => text.split("\n").length - (text.endsWith("\n") ? 1 : 0);

function fakeRoot(attribute = null) {
  const attributes = new Map(attribute === null ? [] : [["data-theme", attribute]]);
  return {
    attributes,
    setAttribute: (name, value) => attributes.set(name, String(value)),
    getAttribute: (name) => (attributes.has(name) ? attributes.get(name) : null),
  };
}

function fakeStorage(initial = {}) {
  const items = new Map(Object.entries(initial));
  return {
    items,
    getItem: (key) => (items.has(key) ? items.get(key) : null),
    setItem: (key, value) => items.set(key, String(value)),
  };
}

const throwingStorage = () => ({
  getItem() {
    throw new DOMException("storage is blocked", "SecurityError");
  },
  setItem() {
    throw new DOMException("storage is blocked", "SecurityError");
  },
});

function fakeButton() {
  const attributes = new Map([["aria-pressed", "false"]]);
  const listeners = [];
  return {
    attributes,
    setAttribute: (name, value) => attributes.set(name, String(value)),
    getAttribute: (name) => attributes.get(name) ?? null,
    addEventListener: (type, handler) => type === "click" && listeners.push(handler),
    click: () => listeners.forEach((handler) => handler({ type: "click" })),
  };
}

// The head script as a browser runs it: a classic script that sees `window` and `document`.
function runInit({ storage, storageThrows = false, matchMedia } = {}) {
  const root = fakeRoot();
  const win = { matchMedia };
  if (storageThrows)
    Object.defineProperty(win, "localStorage", {
      get() {
        throw new DOMException("storage is blocked", "SecurityError");
      },
    });
  else win.localStorage = storage;
  new Function("window", "document", INIT)(win, { documentElement: root });
  return root;
}

// ---- the head script: light unless "dark" was saved ----

test("with no saved choice the page starts light", () => {
  assert.equal(runInit({ storage: fakeStorage() }).getAttribute("data-theme"), null);
  assert.equal(runInit({ storage: undefined }).getAttribute("data-theme"), null, "no storage at all");
});

test("a saved dark starts dark", () => {
  assert.equal(runInit({ storage: fakeStorage({ [THEME_KEY]: "dark" }) }).getAttribute("data-theme"), "dark");
});

test("a saved light starts light", () => {
  assert.notEqual(runInit({ storage: fakeStorage({ [THEME_KEY]: "light" }) }).getAttribute("data-theme"), "dark");
});

test("any other saved text starts light", () => {
  for (const value of ["", "Dark", "DARK", "1", "true", "dark ", "auto", "system", "darker", "null"])
    assert.notEqual(runInit({ storage: fakeStorage({ [THEME_KEY]: value }) }).getAttribute("data-theme"), "dark", value);
});

test("storage that throws, on reading or on opening it, starts light and does not throw", () => {
  assert.equal(runInit({ storage: throwingStorage() }).getAttribute("data-theme"), null);
  assert.equal(runInit({ storageThrows: true }).getAttribute("data-theme"), null);
});

test("the head script is a classic script, within 15 lines, and is not inline", () => {
  assert.doesNotThrow(() => new Function(INIT));
  assert.ok(!/^\s*(import|export)\b/m.test(INIT), "no module syntax");
  assert.ok(lines(INIT) <= 15, `${lines(INIT)} lines`);
});

// ---- the system's own preference changes nothing ----

test("a system that asks for dark still gets light, in the head script and in the module", () => {
  let asked = 0;
  const matchMedia = (query) => {
    asked += 1;
    return { matches: query.includes("dark"), media: query, addEventListener() {} };
  };
  assert.equal(runInit({ storage: fakeStorage(), matchMedia }).getAttribute("data-theme"), null);
  const root = fakeRoot();
  const button = fakeButton();
  globalThis.matchMedia = matchMedia;
  try {
    bindThemeToggle(button, root, fakeStorage());
  } finally {
    delete globalThis.matchMedia;
  }
  assert.equal(currentTheme(root), "light");
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert.equal(asked, 0, "nothing asks the system which scheme it prefers");
});

test("neither file mentions the system's colour scheme query, or any media query", () => {
  for (const [name, source] of [["theme-init.js", INIT], ["theme.js", MODULE]]) {
    assert.ok(!/prefers-color-scheme/.test(source), name);
    assert.ok(!/matchMedia/.test(source), name);
  }
});

// ---- the module ----

test("readTheme: only the saved word dark means dark", () => {
  assert.equal(readTheme(fakeStorage({ [THEME_KEY]: "dark" })), "dark");
  assert.equal(readTheme(fakeStorage({ [THEME_KEY]: "light" })), "light");
  assert.equal(readTheme(fakeStorage({ [THEME_KEY]: "DARK" })), "light");
  assert.equal(readTheme(fakeStorage()), "light");
  assert.equal(readTheme(null), "light");
  assert.equal(readTheme(throwingStorage()), "light");
});

test("storageOf gives null when reaching storage throws or there is none", () => {
  assert.equal(storageOf({}), null);
  const blocked = {};
  Object.defineProperty(blocked, "localStorage", {
    get() {
      throw new DOMException("blocked", "SecurityError");
    },
  });
  assert.equal(storageOf(blocked), null);
  const storage = fakeStorage();
  assert.equal(storageOf({ localStorage: storage }), storage);
});

test("applyTheme writes the attribute and gives back the theme it wrote", () => {
  const root = fakeRoot();
  assert.equal(applyTheme(root, "dark"), "dark");
  assert.equal(root.getAttribute("data-theme"), "dark");
  assert.equal(applyTheme(root, "light"), "light");
  assert.equal(root.getAttribute("data-theme"), "light");
  assert.equal(applyTheme(root, "anything else"), "light");
});

test("toggleTheme flips the attribute and writes bd-theme", () => {
  const root = fakeRoot();
  const storage = fakeStorage();
  assert.equal(toggleTheme(root, storage), "dark");
  assert.equal(root.getAttribute("data-theme"), "dark");
  assert.equal(storage.getItem("bd-theme"), "dark");
  assert.equal(toggleTheme(root, storage), "light");
  assert.equal(root.getAttribute("data-theme"), "light");
  assert.equal(storage.getItem("bd-theme"), "light");
});

test("with storage that throws, toggling still flips the attribute for the visit and does not throw", () => {
  const root = fakeRoot();
  const storage = throwingStorage();
  assert.doesNotThrow(() => toggleTheme(root, storage));
  assert.equal(currentTheme(root), "dark");
  assert.doesNotThrow(() => toggleTheme(root, storage));
  assert.equal(currentTheme(root), "light");
  assert.equal(saveTheme(storage, "dark"), false);
  assert.equal(saveTheme(null, "dark"), false);
  assert.equal(saveTheme(fakeStorage(), "dark"), true);
});

test("the button says pressed while dark is on and writes the choice, both ways", () => {
  const root = fakeRoot();
  const storage = fakeStorage();
  const button = fakeButton();
  bindThemeToggle(button, root, storage);
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert.equal(currentTheme(root), "light");
  button.click();
  assert.equal(currentTheme(root), "dark");
  assert.equal(button.getAttribute("aria-pressed"), "true");
  assert.equal(storage.getItem("bd-theme"), "dark");
  button.click();
  assert.equal(currentTheme(root), "light");
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert.equal(storage.getItem("bd-theme"), "light");
});

test("the button starts in the state that was saved", () => {
  const root = fakeRoot();
  const button = fakeButton();
  bindThemeToggle(button, root, fakeStorage({ [THEME_KEY]: "dark" }));
  assert.equal(currentTheme(root), "dark");
  assert.equal(button.getAttribute("aria-pressed"), "true");
});

test("with storage that throws the button starts light and still toggles", () => {
  const root = fakeRoot();
  const button = fakeButton();
  bindThemeToggle(button, root, throwingStorage());
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert.doesNotThrow(() => button.click());
  assert.equal(button.getAttribute("aria-pressed"), "true");
  assert.equal(currentTheme(root), "dark");
});

test("a page without the button does nothing and does not throw", () => {
  assert.doesNotThrow(() => bindThemeToggle(null, fakeRoot(), fakeStorage()));
  assert.doesNotThrow(() => bindThemeToggle(fakeButton(), null, fakeStorage()));
});

test("importing the module touches nothing and its size stays small", () => {
  assert.ok(lines(MODULE) <= 60, `${lines(MODULE)} lines`);
  assert.ok(!/^\s*(document|window)\./m.test(MODULE), "no DOM global is used at import time");
});

test("ui.js has not grown: new behaviour goes into small modules", () => {
  assert.ok(lines(read("../../app/static/modules/ui.js")) <= 1083);
});
