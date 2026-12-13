// Drives the real page: a typed draft with a red sign puts the focus on the record heading, which is
// described by the banner's title, chips and action; once the focus has been on the Stop button and Stop
// puts it back, the heading holds it without the description, so the danger is not read a second time.
import assert from "node:assert/strict";
import { test } from "node:test";
import { FakeElement } from "./support/fake-dom.mjs";
import { RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
const AUTO_READBACK_MS = 1500;
const DESCRIPTION = "danger-title danger-chips danger-action";
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const ROUTES = {
  "POST /api/extract": {
    json: {
      record: recordOf({ danger_signs: [RED_SIGN] }),
      readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
      red: ["ANC_HIGH_BP"],
      missing: ["beneficiary", "visit_type"],
    },
  },
  "POST /api/tts": CLIP,
};
const CALM_ROUTES = {
  ...ROUTES,
  "POST /api/extract": {
    json: { record: recordOf(), readback_hi: "बीपी एक सौ पचास बटा सौ", red: [], missing: [] },
  },
};

// A browser sends blur to the element that loses the focus; the fake page does not, so it is added here
// (this file runs in its own process, so the change goes no further).
const plainFocus = FakeElement.prototype.focus;
FakeElement.prototype.focus = function focus(...args) {
  const before = this.ownerDocument.focused;
  plainFocus.apply(this, args);
  if (before && before !== this && this.ownerDocument.focused === this) before.fire("blur");
};

async function withApp(routes, run) {
  const app = await startApp({ routes, secure: true });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await run(app);
  } finally {
    app.stop();
  }
}

const describedBy = (app) => app.byId("record-heading").getAttribute("aria-describedby");

test("a red-sign draft gives the heading the focus and the banner as its description", async () => {
  await withApp(ROUTES, (app) => {
    assert.equal(app.visible("danger-banner"), true);
    assert.equal(app.focusedId(), "record-heading");
    assert.equal(describedBy(app), DESCRIPTION);
    for (const id of DESCRIPTION.split(" ")) assert.ok(app.byId(id), `#${id} is in the page`);
    assert.equal(app.byId("danger-banner").getAttribute("role"), "alert", "the alert stays");
  });
});

test("after Stop the heading holds the focus again and no longer carries the description", async () => {
  await withApp(ROUTES, async (app) => {
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.state(), "readback");
    await app.click("stop-button");
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.focusedId(), "record-heading");
    assert.equal(describedBy(app), null);
    assert.equal(app.visible("danger-banner"), true, "the banner itself is still up and still an alert");
  });
});

test("a draft with no danger sign leaves the heading with no description", async () => {
  await withApp(CALM_ROUTES, (app) => {
    assert.equal(app.visible("danger-banner"), false);
    assert.equal(app.focusedId(), "record-heading");
    assert.equal(describedBy(app), null);
  });
});
