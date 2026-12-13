import assert from "node:assert/strict";
import { test } from "node:test";
import { isHeldEnter, isSendKey } from "../../app/static/modules/typed-keys.js";

const key = (init = {}) => ({ key: "Enter", ...init });

test("a plain Enter sends", () => {
  assert.equal(isSendKey(key()), true);
  assert.equal(isSendKey(key({ keyCode: 13, repeat: false, isComposing: false })), true);
});

test("Shift+Enter is a new line, not a send", () => {
  assert.equal(isSendKey(key({ shiftKey: true })), false);
});

test("Alt+Enter does not send", () => {
  assert.equal(isSendKey(key({ altKey: true })), false);
});

test("the Enter that ends a Hindi composition does not send", () => {
  assert.equal(isSendKey(key({ isComposing: true })), false);
  assert.equal(isSendKey(key({ keyCode: 229 })), false);
});

test("a held-down Enter sends once, not again on every repeat", () => {
  assert.equal(isSendKey(key({ repeat: true })), false);
});

test("other keys never send", () => {
  for (const other of ["a", " ", "Tab", "Escape", "NumpadEnter", "ArrowDown"])
    assert.equal(isSendKey({ key: other }), false, other);
});

test("a held plain Enter is told apart from a first press", () => {
  assert.equal(isHeldEnter(key({ repeat: true })), true);
  assert.equal(isHeldEnter(key()), false);
  assert.equal(isHeldEnter(key({ repeat: false })), false);
});

test("a held Enter that is a new line, a composition or another key is not a held send key", () => {
  for (const init of [{ shiftKey: true }, { altKey: true }, { isComposing: true }, { keyCode: 229 }])
    assert.equal(isHeldEnter(key({ repeat: true, ...init })), false, JSON.stringify(init));
  assert.equal(isHeldEnter({ key: "a", repeat: true }), false);
});
