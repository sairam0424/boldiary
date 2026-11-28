import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  STATE_NAMES,
  STATE_TEXT_KEY,
  WS_ERROR_KEY,
  setState,
} from "../../app/static/modules/machine.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));

const CONTRACT_NAMES = [
  "booting",
  "idle",
  "listening",
  "thinking",
  "review",
  "readback",
  "awaiting-confirm",
  "correcting",
  "reconnecting",
  "saved",
  "error",
  "mic-blocked",
  "no-speech",
];

function fakeDoc() {
  const status = { dataset: {} };
  const body = { dataset: {} };
  return { status, body, getElementById: (id) => (id === "status" ? status : null) };
}

test("STATE_NAMES is the frozen list of the 13 contract states", () => {
  assert.deepEqual([...STATE_NAMES], CONTRACT_NAMES);
  assert.ok(Object.isFrozen(STATE_NAMES));
});

test("setState writes data-state on status and body and rejects unknown names", () => {
  const doc = fakeDoc();
  assert.equal(setState("review", doc), "review");
  assert.equal(doc.status.dataset.state, "review");
  assert.equal(doc.body.dataset.state, "review");
  assert.throws(() => setState("nope", doc), RangeError);
  assert.equal(doc.status.dataset.state, "review");
  assert.equal(doc.body.dataset.state, "review");
});

test("every state text key and websocket error key exists in hi.json", () => {
  assert.deepEqual(Object.keys(STATE_TEXT_KEY).sort(), [...CONTRACT_NAMES].sort());
  for (const key of [...Object.values(STATE_TEXT_KEY), ...Object.values(WS_ERROR_KEY)]) {
    assert.ok(Object.hasOwn(DICT, key), `${key} is missing from hi.json`);
  }
});
