import assert from "node:assert/strict";
import { test } from "node:test";
import { sampleControls } from "../../app/static/modules/view-model.js";

const draftFrom = (source) => ({ source });

test("with no draft only the start button shows", () => {
  assert.deepEqual(sampleControls({ draft: null, state: "idle" }), {
    start: true,
    reply: false,
  });
});

test("a sample draft shows both the start and the reply buttons in the review states", () => {
  for (const state of ["review", "readback", "awaiting-confirm"]) {
    assert.deepEqual(sampleControls({ draft: draftFrom("sample"), state }), {
      start: true,
      reply: true,
    });
  }
  assert.equal(sampleControls({ draft: draftFrom("sample"), state: "correcting" }).reply, false);
  assert.equal(sampleControls({ draft: draftFrom("sample"), state: "saved" }).reply, false);
});

test("a spoken or typed draft hides every sample button so a real report is never replaced", () => {
  for (const source of ["voice", "typed"]) {
    for (const state of ["review", "readback", "awaiting-confirm", "correcting"]) {
      assert.deepEqual(sampleControls({ draft: draftFrom(source), state }), {
        start: false,
        reply: false,
      });
    }
  }
});
