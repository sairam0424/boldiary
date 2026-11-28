import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { STATE_NAMES, STATE_TEXT_KEY } from "../../app/static/modules/machine.js";
import { statusKey } from "../../app/static/modules/status-line.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));

test("idle says ready only when the speech engine is ready", () => {
  assert.equal(statusKey({ state: "idle", engine: "true" }), "status.ready");
  assert.equal(statusKey({ state: "idle", engine: "loading" }), "status.loading");
  assert.equal(statusKey({ state: "idle", engine: "false" }), "typed.stt_unavailable");
});

test("waiting for a yes says to speak only while a confirm turn is open", () => {
  assert.equal(statusKey({ state: "awaiting-confirm", turnMode: "confirm" }), "confirm.prompt");
  for (const turnMode of [null, "correct", "report"])
    assert.equal(statusKey({ state: "awaiting-confirm", turnMode }), "confirm.buttons", String(turnMode));
});

test("review says listen only while there is a read-back to hear", () => {
  assert.equal(statusKey({ state: "review", hasReadback: true }), "readback.title");
  assert.equal(statusKey({ state: "review", hasReadback: false }), "confirm.buttons");
  assert.equal(statusKey({ state: "readback", hasReadback: true }), "readback.title");
});

test("an error says what failed when the page knows, and the engine message otherwise", () => {
  assert.equal(statusKey({ state: "error", note: "draft.fail" }), "draft.fail");
  assert.equal(statusKey({ state: "error", note: "turn.stalled" }), "turn.stalled");
  assert.equal(statusKey({ state: "error" }), "status.error");
});

test("a note is for the error state only; every other state keeps its own text", () => {
  assert.equal(statusKey({ state: "saved", note: "draft.fail" }), "save.done");
  assert.equal(statusKey({ state: "thinking" }), "proc.working");
  assert.equal(statusKey({ state: "listening" }), "mic.listening");
  assert.equal(statusKey({ state: "correcting" }), "correct.hint");
});

test("every state has a text and every text exists in hi.json", () => {
  const engines = ["true", "loading", "false"];
  const notes = [null, "draft.fail"];
  for (const state of STATE_NAMES)
    for (const engine of engines)
      for (const note of notes)
        for (const turnMode of [null, "confirm"])
          for (const hasReadback of [true, false]) {
            const key = statusKey({ state, engine, note, turnMode, hasReadback });
            assert.ok(Object.hasOwn(DICT, key), `${state} -> ${key}`);
          }
  for (const state of STATE_NAMES) assert.ok(STATE_TEXT_KEY[state], state);
});
