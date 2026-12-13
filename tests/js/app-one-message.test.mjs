// Drives the real page: a failure that the status line, the mic caption or the card already says is not
// said a second time in a toast. Where a toast is the only cue (a silent reply turn, a failed typed reply)
// it stays.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
    red: ["ANC_HIGH_BP"],
    missing: ["visit_type"],
  },
};
const EXTRACT_FAILS = { status: 500, json: { error: { code: "internal" } } };
const REQUIRED = { status: 422, json: { error: { code: "missing_required", fields: ["visit_type"] } } };
const REPLY_FAILS = { status: 500, json: { error: { code: "boom" } } };
const ROUTES = { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP };

// A sample report heard and made into a draft, read back and waiting for the answer.
async function sampleDraft(app) {
  const socket = await app.sampleTurn("sample-button");
  socket.serverSend({ t: "turn_end", text: "बीपी एक सौ पचास बटा सौ", reason: "silence" });
  await app.settle(AUTO_READBACK_MS);
  app.audio().sources[0].onended();
  await app.settle();
  assert.equal(app.state(), "awaiting-confirm");
}

test("a report turn that heard nothing is said in the status line and the mic caption, and not in a toast", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "turn_end", text: "", reason: "no_speech" });
    await app.settle();
    assert.equal(app.state(), "no-speech");
    assert.equal(app.status(), HINDI["mic.no_speech"]);
    assert.equal(app.text("mic-caption"), app.status(), "the caption under the mic says it too");
    assert.equal(app.visible("toast"), false, "no toast says it again");
  } finally {
    app.stop();
  }
});

test("a draft that cannot be made is said in the status line, and not in a toast", async () => {
  const app = await startApp({ routes: { ...ROUTES, "POST /api/extract": EXTRACT_FAILS }, secure: true });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.state(), "error");
    assert.equal(app.status(), HINDI["draft.fail"]);
    assert.equal(app.visible("toast"), false, "no toast says it again");
  } finally {
    app.stop();
  }
});

test("a save refused for a missing field is said in the card and the amber row, and not in a toast", async () => {
  const app = await startApp({ routes: { ...ROUTES, "POST /api/visits": REQUIRED }, secure: true });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.click("confirm-button");
    assert.equal(app.text("card-alert"), HINDI["field.required"]);
    assert.equal(app.visible("card-alert"), true);
    assert.equal(app.byId("record-visit_type").dataset.status, "amber");
    assert.equal(app.visible("toast"), false, "no toast says it again");
  } finally {
    app.stop();
  }
});

test("a correction turn that heard nothing still says so in a toast: it is the only cue", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await sampleDraft(app);
    const socket = await app.sampleTurn("sample-correct-button");
    assert.equal(app.state(), "correcting");
    socket.serverSend({ t: "turn_end", text: "", reason: "no_speech" });
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.visible("toast"), true);
    assert.equal(app.text("toast"), HINDI["mic.no_speech"]);
  } finally {
    app.stop();
  }
});

test("a typed change that fails still says so in a toast: it is the only cue", async () => {
  const app = await startApp({ routes: { ...ROUTES, "POST /api/reply": REPLY_FAILS }, secure: true });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.visible("record-card"), true);
    app.type("typed-input", "नहीं, फ़ॉलो-अप परसों");
    await app.click("typed-submit");
    assert.equal(app.visible("toast"), true);
    assert.equal(app.text("toast"), HINDI["draft.fail"]);
  } finally {
    app.stop();
  }
});
