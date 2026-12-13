// Drives the real page: a send with nothing written leaves a hint that stays, the cursor in the box and the
// box marked; typing, the next send, or a draft appearing takes it down. The toast is still said as well.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";
import { pressKey } from "./support/fake-dom-inputs.mjs";

const AUTO_READBACK_MS = 1500;
const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
const ROUTES = {
  "POST /api/extract": {
    json: {
      record: recordOf({ danger_signs: [RED_SIGN] }),
      readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
      red: ["ANC_HIGH_BP"],
      missing: ["beneficiary", "visit_type"],
    },
  },
  "POST /api/tts": { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } },
};

const box = (app) => app.byId("typed-input");

test("an empty send keeps a visible hint, marks the box and puts the cursor in it, besides the toast", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    assert.equal(app.visible("typed-hint"), false);
    await app.click("typed-submit");
    assert.equal(app.visible("typed-hint"), true);
    assert.equal(app.text("typed-hint"), HINDI["typed.empty"]);
    assert.equal(box(app).getAttribute("aria-invalid"), "true");
    assert.equal(box(app).getAttribute("aria-describedby"), "typed-hint");
    assert.equal(app.focusedId(), "typed-input");
    assert.equal(app.text("toast"), HINDI["typed.empty"], "the toast stays");
    app.clock.advance(60_000);
    assert.equal(app.visible("toast"), false, "the toast goes");
    assert.equal(app.visible("typed-hint"), true, "the hint does not");
  } finally {
    app.stop();
  }
});

test("Enter in an empty box leaves the same hint", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    pressKey(box(app), "Enter");
    await app.settle();
    assert.equal(app.visible("typed-hint"), true);
    assert.equal(box(app).getAttribute("aria-invalid"), "true");
  } finally {
    app.stop();
  }
});

test("typing takes the hint and the marks down", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await app.click("typed-submit");
    box(app).value = "ब";
    box(app).fire("input");
    assert.equal(app.visible("typed-hint"), false);
    assert.equal(box(app).getAttribute("aria-invalid"), null);
    assert.equal(box(app).getAttribute("aria-describedby"), null);
  } finally {
    app.stop();
  }
});

test("the next send with words takes the hint down and makes the draft", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await app.click("typed-submit");
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.visible("typed-hint"), false);
    assert.equal(box(app).getAttribute("aria-invalid"), null);
    assert.equal(box(app).getAttribute("aria-describedby"), null);
    assert.equal(app.visible("record-card"), true);
  } finally {
    app.stop();
  }
});

test("a second empty send keeps the hint", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await app.click("typed-submit");
    await app.click("typed-submit");
    assert.equal(app.visible("typed-hint"), true);
    assert.equal(box(app).getAttribute("aria-describedby"), "typed-hint");
  } finally {
    app.stop();
  }
});

test("a hint left over from an empty send is gone once a spoken draft opens", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await app.click("typed-submit");
    assert.equal(app.visible("typed-hint"), true);
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "turn_end", text: REPORT, reason: "silence" });
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.visible("record-card"), true, "the spoken report became a draft");
    assert.equal(app.visible("typed-hint"), false);
    assert.equal(box(app).getAttribute("aria-invalid"), null);
    assert.equal(box(app).getAttribute("aria-describedby"), null);
  } finally {
    app.stop();
  }
});

test("with a draft open, an empty change is hinted too", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.click("typed-submit");
    assert.equal(app.visible("typed-hint"), true);
    assert.equal(app.focusedId(), "typed-input");
  } finally {
    app.stop();
  }
});
