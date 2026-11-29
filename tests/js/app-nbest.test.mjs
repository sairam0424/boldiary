// Drives the real page over a live voice turn (a fake microphone and a fake speech socket): the
// alternatives that the server's turn_end carries reach the draft call and the reply call of that
// turn, and nothing else. Typed text, a sample clip and any other turn send none.
import assert from "node:assert/strict";
import { test } from "node:test";
import { RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";
import { FakeAudioWorkletNode, fakeMediaDevices } from "./support/fakes.mjs";

const SAID = "बीपी एक सौ पचास बटा सौ";
const ALTS = ["बीपी एक सौ पचास बटा", "बीपी एक सौ पचास"];
const REPLY_ALTS = ["नहीं फ़ॉलो-अप कल", "नहीं फ़ॉलो-अप परसों"];
const AUTO_READBACK_MS = 1500;
const READY = { t: "ready", model: "vosk-test", max_turn_s: 60 };
const RECORD = recordOf({ danger_signs: [RED_SIGN] });
const ROUTES = {
  "POST /api/extract": {
    json: {
      record: RECORD,
      readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
      red: ["ANC_HIGH_BP"],
      missing: ["beneficiary", "visit_type"],
    },
  },
  "POST /api/tts": { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } },
  "POST /api/reply": {
    json: { command: { kind: "ignore", ask: null, field: null }, record: RECORD, speak_text: "", changed: [], red: [], missing: [] },
  },
};
const WORDS_SENT = [{ w: "बीपी", c: 0.9 }];

// The page with a microphone that works, so a turn can be a live voice turn and not a sample.
async function startVoiceApp() {
  const app = await startApp({ routes: ROUTES, secure: true });
  globalThis.navigator.mediaDevices = fakeMediaDevices();
  globalThis.AudioWorkletNode = FakeAudioWorkletNode;
  return {
    app,
    stop() {
      delete globalThis.AudioWorkletNode;
      app.stop();
    },
  };
}

const callsTo = (app, url) => app.net.calls.filter((call) => call.url === url);

// Presses a button that opens a live turn and lets a new speech socket say ready.
async function openVoiceTurn(app, buttonId) {
  await app.click(buttonId);
  const socket = app.socket();
  if (socket.sentJson().every((message) => message.t !== "turn")) socket.serverSend(READY);
  await app.settle();
  return socket;
}

// A spoken report, ended by the server with `end` (its extra fields, such as alts, ride on turn_end).
async function spokenReport(app, end = {}) {
  const socket = await openVoiceTurn(app, "mic-button");
  assert.equal(app.state(), "listening");
  assert.deepEqual(socket.sentJson().at(-1), { t: "turn", mode: "report" });
  socket.serverSend({ t: "final", text: SAID, words: [{ w: "बीपी", c: 0.9 }] });
  socket.serverSend({ t: "turn_end", text: SAID, reason: "silence", ...end });
  await app.settle();
  return socket;
}

// The read-back plays to its end, which opens the spoken confirm turn.
async function readBackToEnd(app, socket) {
  await app.settle(AUTO_READBACK_MS);
  app.audio().sources[0].onended();
  await app.settle();
  assert.equal(app.state(), "awaiting-confirm");
  assert.deepEqual(socket.sentJson().at(-1), { t: "turn", mode: "confirm" });
}

test("a spoken report's alternatives go to the draft call with the text and the word confidences", async () => {
  const { app, stop } = await startVoiceApp();
  try {
    await spokenReport(app, { alts: ALTS });
    const [extract] = callsTo(app, "/api/extract");
    assert.deepEqual(extract.body, { text: SAID, word_conf: WORDS_SENT, alternatives: ALTS });
    assert.equal(callsTo(app, "/api/extract").length, 1);
    assert.equal(app.visible("record-card"), true);
  } finally {
    stop();
  }
});

test("a turn_end with no alts, or with malformed alts, sends today's exact draft body", async () => {
  const today = JSON.stringify({ text: SAID, word_conf: WORDS_SENT });
  for (const end of [{}, { alts: null }, { alts: SAID }, { alts: [] }, { alts: [null, 3, "", "  "] }, { alts: { 0: "x" } }]) {
    const { app, stop } = await startVoiceApp();
    try {
      await spokenReport(app, end);
      const [extract] = callsTo(app, "/api/extract");
      assert.equal(extract.rawBody, today, `for ${JSON.stringify(end)}`);
      assert.equal(app.visible("record-card"), true, "the page still makes the record");
      assert.equal(app.state(), "review");
    } finally {
      stop();
    }
  }
});

test("the page works with the field absent: report, read-back, spoken reply, all as before", async () => {
  const { app, stop } = await startVoiceApp();
  try {
    const socket = await spokenReport(app);
    await readBackToEnd(app, socket);
    socket.serverSend({ t: "turn_end", text: "हाँ", reason: "silence" });
    await app.settle();
    const [reply] = callsTo(app, "/api/reply");
    assert.equal(reply.rawBody, JSON.stringify({ text: "हाँ", record: RECORD, state: "awaiting-confirm" }));
    assert.equal(app.warnings.filter((line) => /fail/i.test(line)).length, 0);
    assert.equal(app.visible("error-banner"), false);
  } finally {
    stop();
  }
});

test("a spoken confirm or correction passes its own turn's alternatives to the reply call", async () => {
  const { app, stop } = await startVoiceApp();
  try {
    const socket = await spokenReport(app);
    await readBackToEnd(app, socket);
    socket.serverSend({ t: "turn_end", text: "नहीं", reason: "silence", alts: REPLY_ALTS });
    await app.settle();
    const [confirm] = callsTo(app, "/api/reply");
    assert.deepEqual(confirm.body, {
      text: "नहीं",
      record: RECORD,
      state: "awaiting-confirm",
      alternatives: REPLY_ALTS,
    });

    // the reply was ignored, so the spoken confirm turn opens again; its turn_end has no alts
    assert.deepEqual(socket.sentJson().at(-1), { t: "turn", mode: "confirm" });
    socket.serverSend({ t: "turn_end", text: "हाँ", reason: "silence" });
    await app.settle();
    const second = callsTo(app, "/api/reply")[1];
    assert.equal(second.rawBody, JSON.stringify({ text: "हाँ", record: RECORD, state: "awaiting-confirm" }));

    const corrector = await openVoiceTurn(app, "correct-button");
    assert.equal(app.state(), "correcting");
    assert.deepEqual(corrector.sentJson().at(-1), { t: "turn", mode: "correct" });
    corrector.serverSend({ t: "turn_end", text: "फ़ॉलो-अप परसों", reason: "silence", alts: ["फ़ॉलो-अप कल"] });
    await app.settle();
    const correction = callsTo(app, "/api/reply")[2];
    assert.deepEqual(correction.body, {
      text: "फ़ॉलो-अप परसों",
      record: RECORD,
      state: "correcting",
      alternatives: ["फ़ॉलो-अप कल"],
    });
  } finally {
    stop();
  }
});

test("typed text sends no alternatives, not as a report and not as a reply to a spoken draft", async () => {
  const { app, stop } = await startVoiceApp();
  try {
    await spokenReport(app, { alts: ALTS });
    assert.deepEqual(callsTo(app, "/api/extract")[0].body.alternatives, ALTS);

    app.type("typed-input", "फ़ॉलो-अप परसों");
    await app.click("typed-submit");
    const [typedReply] = callsTo(app, "/api/reply");
    assert.equal(typedReply.body.text, "फ़ॉलो-अप परसों");
    assert.equal(Object.hasOwn(typedReply.body, "alternatives"), false, "the draft's alts are not kept for later");
    assert.equal(typedReply.rawBody, JSON.stringify({ text: "फ़ॉलो-अप परसों", record: RECORD, state: typedReply.body.state }));
  } finally {
    stop();
  }
});

test("a typed report sends the plain body", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", SAID);
    await app.click("typed-submit");
    const [extract] = callsTo(app, "/api/extract");
    assert.equal(extract.rawBody, JSON.stringify({ text: SAID }));
    assert.equal(app.visible("record-card"), true);
  } finally {
    app.stop();
  }
});

test("a sample clip sends no alternatives even when the server offers some", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "turn_end", text: SAID, reason: "silence", alts: ALTS });
    await app.settle();
    const [extract] = callsTo(app, "/api/extract");
    assert.equal(extract.rawBody, JSON.stringify({ text: SAID }));
    assert.equal(app.visible("record-card"), true);

    await app.settle(AUTO_READBACK_MS);
    app.audio().sources[0].onended();
    await app.settle();
    const answer = await app.sampleTurn("sample-confirm-button");
    answer.serverSend({ t: "turn_end", text: "हाँ", reason: "silence", alts: REPLY_ALTS });
    await app.settle();
    const [reply] = callsTo(app, "/api/reply");
    assert.equal(Object.hasOwn(reply.body, "alternatives"), false);
  } finally {
    app.stop();
  }
});

test("a turn that was abandoned lends its alternatives to no later turn", async () => {
  const { app, stop } = await startVoiceApp();
  try {
    const listening = await openVoiceTurn(app, "mic-button");
    assert.equal(app.state(), "listening");
    // she types a report instead: the open turn is dropped, with its socket
    app.type("typed-input", "टाइप की हुई रिपोर्ट");
    await app.click("typed-submit");
    assert.ok(listening.readyState >= 2, "the abandoned turn's socket is closed");
    // the server's answer for the dropped turn arrives late
    listening.serverSend({ t: "turn_end", text: SAID, reason: "silence", alts: ALTS });
    await app.settle();
    const extracts = callsTo(app, "/api/extract");
    assert.equal(extracts.length, 1, "the late turn_end made no second draft");
    assert.equal(extracts[0].rawBody, JSON.stringify({ text: "टाइप की हुई रिपोर्ट" }));
  } finally {
    stop();
  }
});

test("a turn that was replaced lends its alternatives to no other turn", async () => {
  const { app, stop } = await startVoiceApp();
  try {
    const socket = await spokenReport(app);
    await readBackToEnd(app, socket);
    // she presses "change one thing": the confirm turn is dropped and a correction turn opens on a new socket
    const corrector = await openVoiceTurn(app, "correct-button");
    assert.notEqual(corrector, socket);
    socket.serverSend({ t: "turn_end", text: "हाँ", reason: "silence", alts: REPLY_ALTS });
    await app.settle();
    assert.equal(callsTo(app, "/api/reply").length, 0, "the dropped turn's late answer made no reply call");
    corrector.serverSend({ t: "turn_end", text: "फ़ॉलो-अप परसों", reason: "silence" });
    await app.settle();
    const [reply] = callsTo(app, "/api/reply");
    assert.equal(reply.rawBody, JSON.stringify({ text: "फ़ॉलो-अप परसों", record: RECORD, state: "correcting" }));
  } finally {
    stop();
  }
});
