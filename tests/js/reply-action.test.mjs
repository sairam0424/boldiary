import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  ASK_TOAST,
  AUTO_READBACK_DELAY_MS,
  replyAction,
  voiceTurnAllowed,
} from "../../app/static/modules/view-model.js";

const DICT = JSON.parse(
  readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"),
);

test("replyAction maps each command kind to a page action", () => {
  for (const [kind, action] of [
    ["patch", "patch"],
    ["confirm", "confirm"],
    ["ignore", "ignore"],
    ["stop_tts", "stop"],
  ]) {
    assert.deepEqual(replyAction({ kind }), { action, toastKey: null });
  }
  assert.deepEqual(replyAction({ kind: "ask", ask: "which_field" }), {
    action: "ask",
    toastKey: "correct.unclear",
  });
});

test("every ask maps to a toast text that exists", () => {
  for (const [ask, key] of Object.entries(ASK_TOAST))
    assert.ok(key in DICT, `${ask} -> ${key}`);
  assert.equal(ASK_TOAST.reask, "confirm.prompt");
  assert.deepEqual(Object.keys(ASK_TOAST).sort(), [
    "name_pick",
    "need_value",
    "one_at_a_time",
    "reask",
    "repeat",
    "which_field",
  ]);
});

test("voice turns stop after 3 corrections or 2 silent turns", () => {
  assert.equal(voiceTurnAllowed({ corrections: 2, timeouts: 1 }), true);
  assert.equal(voiceTurnAllowed({ corrections: 3, timeouts: 0 }), false);
  assert.equal(voiceTurnAllowed({ corrections: 0, timeouts: 2 }), false);
  assert.equal(AUTO_READBACK_DELAY_MS, 1500);
});
