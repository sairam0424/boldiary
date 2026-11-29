import assert from "node:assert/strict";
import { test } from "node:test";
import {
  MAX_ALTERNATIVES,
  MAX_ALTERNATIVE_CHARS,
  cleanAlternatives,
  turnAlternatives,
} from "../../app/static/modules/nbest.js";

test("the limits are the contract's: four hypotheses of at most 2000 characters", () => {
  assert.equal(MAX_ALTERNATIVES, 4);
  assert.equal(MAX_ALTERNATIVE_CHARS, 2000);
});

test("good alternatives pass through in order, trimmed", () => {
  assert.deepEqual(cleanAlternatives(["बीपी एक सौ", "  बीपी एक सौ पचास  "]), ["बीपी एक सौ", "बीपी एक सौ पचास"]);
});

test("a missing or malformed field gives an empty list and never throws", () => {
  for (const raw of [undefined, null, "", "बीपी", 7, true, {}, { 0: "x", length: 1 }, () => ["x"]]) {
    assert.deepEqual(cleanAlternatives(raw), [], `for ${String(raw)}`);
  }
});

test("items that are not strings, or are blank after trimming, are dropped", () => {
  assert.deepEqual(cleanAlternatives([null, 3, {}, ["x"], "", "   ", "\n\t", "ठीक", undefined, false]), ["ठीक"]);
});

test("at most four are kept and skipped items do not use up a place", () => {
  const six = ["a", "b", "c", "d", "e", "f"];
  assert.deepEqual(cleanAlternatives(six), ["a", "b", "c", "d"]);
  assert.deepEqual(cleanAlternatives([null, "a", "", "b", 1, "c", "d", "e"]), ["a", "b", "c", "d"]);
});

test("each alternative is cut to 2000 characters, counted as code points like the server counts them", () => {
  const long = "क".repeat(2500);
  const [cut] = cleanAlternatives([long]);
  assert.equal(Array.from(cut).length, 2000);
  assert.equal(cut, "क".repeat(2000));
  const exact = "ख".repeat(2000);
  assert.deepEqual(cleanAlternatives([exact]), [exact]);
  const astral = "😀".repeat(2100);
  const [astralCut] = cleanAlternatives([astral]);
  assert.equal(Array.from(astralCut).length, 2000);
  assert.equal(astralCut, "😀".repeat(2000), "no half of a surrogate pair is left");
});

test("the cleaned list is frozen and the list that was passed in is not changed", () => {
  const raw = [" a ", "b"];
  const clean = cleanAlternatives(raw);
  assert.equal(Object.isFrozen(clean), true);
  assert.deepEqual(raw, [" a ", "b"]);
  assert.equal(Object.isFrozen(cleanAlternatives(undefined)), true);
});

test("a sample turn passes none, whatever the server said", () => {
  assert.deepEqual(turnAlternatives({ alts: ["बीपी"] }, true), []);
});

test("a voice turn passes the alternatives its turn_end carried, cleaned", () => {
  assert.deepEqual(turnAlternatives({ alts: [" बीपी ", 4, ""] }, false), ["बीपी"]);
});

test("a turn_end with no alts, or no event at all, passes none", () => {
  assert.deepEqual(turnAlternatives({ text: "x" }, false), []);
  assert.deepEqual(turnAlternatives({ alts: "बीपी" }, false), []);
  assert.deepEqual(turnAlternatives(undefined, false), []);
  assert.deepEqual(turnAlternatives(null, false), []);
});
