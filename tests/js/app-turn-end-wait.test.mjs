// Drives the real page: after Stop the page shows that it is working, and does not wait for ever.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const SAMPLE_END_MS = 1500;
const TURN_END_WAIT_MS = 6000;
const AUTO_READBACK_MS = 1500;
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

async function sampleDraft(app) {
  const socket = await app.sampleTurn("sample-button");
  socket.serverSend({ t: "turn_end", text: "बीपी एक सौ पचास बटा सौ", reason: "silence" });
  await app.settle(AUTO_READBACK_MS);
  app.audio().sources[0].onended();
  await app.settle();
  assert.equal(app.state(), "awaiting-confirm");
}

test("after the end of a report turn the page says it is working, and the mic is not shown as live", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await app.sampleTurn("sample-button");
    assert.equal(app.state(), "listening");
    assert.equal(app.status(), HINDI["mic.listening"]);
    await app.settle(SAMPLE_END_MS);
    assert.equal(app.state(), "thinking");
    assert.equal(app.status(), HINDI["proc.working"]);
    assert.equal(app.byId("mic-button").getAttribute("aria-pressed"), "false");
    assert.equal(app.socket().sentJson().at(-1).t, "end_turn");
  } finally {
    app.stop();
  }
});

test("a turn_end that never comes is given up after a few seconds, with a clear error and a closed socket", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await app.sampleTurn("sample-button");
    await app.settle(SAMPLE_END_MS);
    const socket = app.socket();
    await app.settle(TURN_END_WAIT_MS - 1);
    assert.equal(app.state(), "thinking", "gave up too early");
    await app.settle(1);
    assert.equal(app.state(), "error");
    assert.equal(app.text("error-banner"), HINDI["turn.stalled"]);
    assert.equal(app.visible("error-banner"), true);
    assert.equal(app.status(), HINDI["turn.stalled"]);
    assert.ok(socket.readyState >= 2, "the stalled socket is closed so the server frees the slot");
    // the next try opens a fresh turn
    const again = await app.sampleTurn("sample-button");
    assert.notEqual(again, socket);
    assert.equal(app.state(), "listening");
  } finally {
    app.stop();
  }
});

test("a turn_end that comes in time is made into a draft and the watchdog does nothing", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    await app.settle(SAMPLE_END_MS);
    await app.settle(TURN_END_WAIT_MS - 1000);
    socket.serverSend({ t: "turn_end", text: "बीपी एक सौ पचास बटा सौ", reason: "silence" });
    await app.settle();
    assert.equal(app.visible("record-card"), true);
    await app.settle(TURN_END_WAIT_MS * 2);
    assert.equal(app.visible("error-banner"), false);
    assert.equal(app.states.includes("error"), false);
  } finally {
    app.stop();
  }
});

test("a correction that is not answered keeps the draft, shows the work, then points to the buttons", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await sampleDraft(app);
    await app.sampleTurn("sample-correct-button");
    await app.settle(SAMPLE_END_MS);
    assert.equal(app.status(), HINDI["proc.working"]);
    assert.equal(app.state(), "correcting", "the state a reply is sent in does not change");
    assert.equal(app.visible("confirm-button"), true);
    await app.settle(TURN_END_WAIT_MS);
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.visible("error-banner"), false);
    assert.equal(app.text("toast"), HINDI["turn.stalled_buttons"]);
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.status(), HINDI["confirm.buttons"]);
  } finally {
    app.stop();
  }
});

test("a spoken yes is still sent in the awaiting-confirm state, after the processing wait", async () => {
  const replies = [];
  const app = await startApp({
    routes: {
      ...ROUTES,
      "POST /api/reply": (call) => {
        replies.push(call.body.state);
        return {
          json: {
            command: { kind: "confirm", ask: null, field: null },
            record: call.body.record,
            speak_text: "",
            changed: [],
            red: [],
            missing: [],
          },
        };
      },
      "POST /api/visits": { status: 201, json: { id: 1, red: [] } },
    },
    secure: true,
  });
  try {
    await sampleDraft(app);
    const socket = await app.sampleTurn("sample-confirm-button");
    await app.settle(SAMPLE_END_MS);
    assert.equal(app.status(), HINDI["proc.working"]);
    socket.serverSend({ t: "turn_end", text: "हाँ", reason: "silence" });
    await app.settle();
    assert.deepEqual(replies, ["awaiting-confirm"]);
    assert.equal(app.state(), "saved");
  } finally {
    app.stop();
  }
});
