// Drives the real page with a speech socket that fails during a turn.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const OLD_SENTENCE = "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: OLD_SENTENCE,
    red: ["ANC_HIGH_BP"],
    missing: ["beneficiary", "visit_type"],
  },
};
const ROUTES = { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP };

// A sample report heard and made into a draft, read back and waiting for the answer.
async function sampleDraft(app) {
  const socket = await app.sampleTurn("sample-button");
  socket.serverSend({ t: "turn_end", text: "बीपी एक सौ पचास बटा सौ", reason: "silence" });
  await app.settle(AUTO_READBACK_MS);
  app.audio().sources[0].onended();
  await app.settle();
  assert.equal(app.state(), "awaiting-confirm");
  return socket;
}

test("a fatal speech error during a correction is told once, and points to the buttons", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await sampleDraft(app);
    const socket = await app.sampleTurn("sample-correct-button");
    assert.equal(app.state(), "correcting");
    socket.serverSend({ t: "error", code: "idle", msg: "no audio", fatal: true });
    socket.serverClose(1000);
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm", "the draft is still there to confirm or correct");
    assert.equal(app.visible("error-banner"), false, "no red alert for a recoverable loss");
    assert.equal(app.text("toast"), HINDI["ws.lost_buttons"]);
    assert.doesNotMatch(app.text("toast"), /माइक/);
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.visible("confirm-button"), true);
    assert.equal(app.states.filter((state) => state === "error").length, 0);
  } finally {
    app.stop();
  }
});

test("a fatal speech error during a report is one red message and one error state", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    assert.equal(app.state(), "listening");
    socket.serverSend({ t: "error", code: "idle", msg: "no audio", fatal: true });
    socket.serverClose(1000);
    await app.settle();
    assert.equal(app.states.filter((state) => state === "error").length, 1);
    assert.equal(app.text("error-banner"), HINDI["ws.lost"]);
    assert.equal(app.visible("error-banner"), true);
  } finally {
    app.stop();
  }
});

test("a socket that drops in the middle of a correction is told once, with the buttons named", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await sampleDraft(app);
    const socket = await app.sampleTurn("sample-correct-button");
    socket.serverClose(1006);
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.visible("error-banner"), false);
    assert.equal(app.text("toast"), HINDI["ws.lost_buttons"]);
  } finally {
    app.stop();
  }
});
