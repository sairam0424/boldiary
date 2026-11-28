// Drives the real page: the line that says what to do now must be true of the page right now.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, READY_STATUS, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
const AUTO_READBACK_MS = 1500;
const POLL_MS = 2000;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
    red: ["ANC_HIGH_BP"],
    missing: ["beneficiary", "visit_type"],
  },
};
const ROUTES = { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP };
const LOADING = { ...READY_STATUS, stt: { state: "loading" } };

test("a typed draft that waits for a yes tells her to press the button, not to speak", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.settle(AUTO_READBACK_MS);
    app.audio().sources[0].onended();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.status(), HINDI["confirm.buttons"]);
    assert.equal(app.byId("mic-button").getAttribute("aria-pressed"), "false");
  } finally {
    app.stop();
  }
});

test("a sample draft that waits for a yes tells her to press a button too", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "turn_end", text: "बीपी एक सौ पचास बटा सौ", reason: "silence" });
    await app.settle(AUTO_READBACK_MS);
    app.audio().sources[0].onended();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.status(), HINDI["confirm.buttons"]);
  } finally {
    app.stop();
  }
});

test("while the speech engine is still loading the headline says so, then ready once it is", async () => {
  let status = LOADING;
  const app = await startApp({ routes: { "GET /api/status": () => ({ json: status }) } });
  try {
    assert.equal(app.state(), "idle");
    assert.equal(app.status(), HINDI["status.loading"]);
    assert.equal(app.byId("sample-button").disabled, true);
    status = READY_STATUS;
    await app.settle(POLL_MS);
    assert.equal(app.status(), HINDI["status.ready"]);
    assert.equal(app.byId("sample-button").disabled, false);
  } finally {
    app.stop();
  }
});

test("a speech engine that is not available says to type, not that all is ready", async () => {
  const app = await startApp({
    routes: { "GET /api/status": { json: { ...READY_STATUS, stt: { state: "unavailable" } } } },
  });
  try {
    assert.equal(app.state(), "idle");
    assert.equal(app.status(), HINDI["typed.stt_unavailable"]);
  } finally {
    app.stop();
  }
});

test("when the engine never gets ready the page stops polling and says what to do", async () => {
  const app = await startApp({ routes: { "GET /api/status": { json: LOADING } } });
  try {
    for (let poll = 0; poll < 70; poll += 1) await app.settle(POLL_MS);
    assert.equal(app.text("error-banner"), HINDI["status.slow"]);
    assert.equal(app.byId("error-banner").dataset.tone, "warn");
    assert.equal(app.status(), HINDI["status.loading"]);
    const polls = app.net.calls.filter((call) => call.url === "/api/status").length;
    await app.settle(POLL_MS * 5);
    assert.equal(app.net.calls.filter((call) => call.url === "/api/status").length, polls);
  } finally {
    app.stop();
  }
});

test("a draft that fails says the record could not be made, not that the voice engine did not start", async () => {
  const app = await startApp({
    routes: { "POST /api/extract": { status: 500, json: { error: { code: "internal" } } } },
    secure: true,
  });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.state(), "error");
    assert.equal(app.status(), HINDI["draft.fail"]);
    assert.notEqual(app.status(), HINDI["status.error"]);
  } finally {
    app.stop();
  }
});

test("an earlier red message goes away when the next draft is made", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "error", code: "idle", msg: "no audio", fatal: true });
    socket.serverClose(1000);
    await app.settle();
    assert.equal(app.visible("error-banner"), true);
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.visible("error-banner"), false);
  } finally {
    app.stop();
  }
});

test("the notice that there is no microphone here stays after a draft", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    assert.equal(app.text("error-banner"), HINDI["mic.insecure"]);
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.text("error-banner"), HINDI["mic.insecure"]);
  } finally {
    app.stop();
  }
});
