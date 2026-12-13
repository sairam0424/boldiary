// Enter in a number box of the BP panel moves on to the next box when this one is done and the next is empty.
// boxAfterEnter is the pure part: it names the box to move to, or says null when Enter should do what it did.
import assert from "node:assert/strict";
import { test } from "node:test";
import { BP_FIX } from "../../app/static/modules/numeric-fix.js";
import { boxAfterEnter } from "../../app/static/modules/send-gate.js";

const after = (values, from) => boxAfterEnter(BP_FIX, values, from);

test("a finished upper number with an empty lower box names the lower box", () => {
  assert.equal(after({ sys: "150", dia: "" }, "sys"), "dia");
  assert.equal(after({ sys: "150", dia: "   " }, "sys"), "dia");
});

test("the bounds themselves count as inside", () => {
  assert.equal(after({ sys: "60", dia: "" }, "sys"), "dia");
  assert.equal(after({ sys: "260", dia: "" }, "sys"), "dia");
});

test("a number outside its bounds, or not a whole number, stays where it is", () => {
  for (const sys of ["59", "261", "999", "", "  ", "abc", "15.5", "1e2", "-150", "1500"])
    assert.equal(after({ sys, dia: "" }, "sys"), null, JSON.stringify(sys));
});

test("with the lower box already filled there is nowhere to move: Enter sends as before", () => {
  assert.equal(after({ sys: "150", dia: "100" }, "sys"), null);
  assert.equal(after({ sys: "150", dia: "999" }, "sys"), null, "a bad lower number is for the send to name");
});

test("Enter in the lower box is unchanged, whatever the upper box holds", () => {
  assert.equal(after({ sys: "", dia: "100" }, "dia"), null);
  assert.equal(after({ sys: "150", dia: "100" }, "dia"), null);
});

test("a box the panel does not have gives null", () => {
  assert.equal(after({ sys: "150", dia: "" }, "pulse"), null);
  assert.equal(after({ sys: "150", dia: "" }, undefined), null);
});
