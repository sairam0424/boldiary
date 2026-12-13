import assert from "node:assert/strict";
import { test } from "node:test";
import { isSendKey } from "../../app/static/modules/typed-keys.js";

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
