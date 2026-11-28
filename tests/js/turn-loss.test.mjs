import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { lostTurnKey } from "../../app/static/modules/turn-loss.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));

test("a lost report points to the microphone, as before", () => {
  assert.equal(lostTurnKey("report", "idle"), "ws.lost");
  assert.equal(lostTurnKey("report", "closed"), "ws.lost");
  assert.equal(lostTurnKey("report", "busy"), "ws.busy");
  assert.equal(lostTurnKey("report", "stt_unavailable"), "typed.stt_unavailable");
});

test("a lost confirm or correct points to the buttons, because the record is on screen", () => {
  for (const mode of ["confirm", "correct"]) {
    assert.equal(lostTurnKey(mode, "idle"), "ws.lost_buttons");
    assert.equal(lostTurnKey(mode, "closed"), "ws.lost_buttons");
    assert.equal(lostTurnKey(mode, "bad_frame"), "ws.lost_buttons");
    assert.equal(lostTurnKey(mode, "busy"), "ws.busy");
    assert.equal(lostTurnKey(mode, "stt_unavailable"), "typed.stt_unavailable");
  }
});

test("none of the texts for a lost turn tells her to press the microphone in a reply", () => {
  assert.doesNotMatch(DICT["ws.lost_buttons"], /माइक/);
  for (const key of ["ws.lost", "ws.lost_buttons"]) assert.ok(DICT[key].trim().length > 0, key);
});

test("a turn that the engine never answered has its own text, for a report and for a reply", () => {
  assert.equal(lostTurnKey("report", "stalled"), "turn.stalled");
  assert.equal(lostTurnKey("correct", "stalled"), "turn.stalled_buttons");
  assert.equal(lostTurnKey("confirm", "stalled"), "turn.stalled_buttons");
  for (const key of ["turn.stalled", "turn.stalled_buttons"]) assert.ok(DICT[key].trim().length > 0, key);
  assert.doesNotMatch(DICT["turn.stalled_buttons"], /माइक/);
});
