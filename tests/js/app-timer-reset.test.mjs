// Drives the real page: the timer and the waveform belong to a turn, so a saved or dropped visit leaves
// them at rest, and the live regions of the capture area stay quiet while a turn is open.
import assert from "node:assert/strict";
import { test } from "node:test";
import { RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const SAMPLE_END_MS = 1500;
const AUTO_READBACK_MS = 1500;
const TICK_MS = 250;
const SIX_SECONDS = 6000;
const REPORT = "बीपी एक सौ पचास बटा सौ";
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
  "POST /api/visits": { status: 201, json: { id: 1, red: ["ANC_HIGH_BP"] } },
};

// The page times a turn with Date.now(), which the harness does not fake: this makes six seconds pass.
function withClock(body) {
  return async () => {
    const realNow = Date.now;
    const realStyle = globalThis.getComputedStyle;
    let nowMs = 1_000_000;
    Date.now = () => nowMs;
    globalThis.getComputedStyle = () => ({ color: "rgb(27, 94, 32)" });
    try {
      await body({ pass: (ms) => (nowMs += ms) });
    } finally {
      Date.now = realNow;
      if (realStyle) globalThis.getComputedStyle = realStyle;
      else delete globalThis.getComputedStyle;
    }
  };
}

// A canvas that records what is drawn on it ("bar" for a level, "clear" for clearRect).
function recordCanvas(app) {
  const log = [];
  const context = {
    clearRect: () => log.push("clear"),
    fillRect: () => log.push("bar"),
    fillStyle: "",
  };
  app.byId("waveform").getContext = () => context;
  return log;
}

// A spoken report heard from a sample clip, six seconds long, made into a draft that was read back.
async function sampleDraft(app, pass) {
  const socket = await app.sampleTurn("sample-button");
  pass(SIX_SECONDS);
  await app.settle(TICK_MS);
  assert.equal(app.text("timer"), "00:06", "the timer ticked while the turn was open");
  socket.serverSend({ t: "turn_end", text: REPORT, reason: "silence" });
  await app.settle(AUTO_READBACK_MS);
  app.audio().sources[0].onended();
  await app.settle();
  assert.equal(app.state(), "awaiting-confirm");
}

test(
  "a saved visit leaves the timer at 00:00 and the waveform empty",
  withClock(async ({ pass }) => {
    const app = await startApp({ routes: ROUTES, secure: true });
    try {
      const drawn = recordCanvas(app);
      await sampleDraft(app, pass);
      assert.equal(drawn.at(-1), "bar", "the turn left a line on the waveform");
      await app.click("confirm-button");
      assert.equal(app.state(), "saved");
      assert.equal(app.text("timer"), "00:00", "the timer still shows the turn that was saved");
      assert.equal(drawn.at(-1), "clear", "the waveform keeps a leftover line");
    } finally {
      app.stop();
    }
  }),
);

test(
  "a cancelled draft leaves the timer at 00:00 and the waveform empty",
  withClock(async ({ pass }) => {
    const app = await startApp({ routes: ROUTES, secure: true });
    try {
      const drawn = recordCanvas(app);
      await sampleDraft(app, pass);
      await app.click("cancel-draft");
      assert.equal(app.state(), "idle");
      assert.equal(app.text("timer"), "00:00", "the timer still shows the turn that was dropped");
      assert.equal(drawn.at(-1), "clear", "the waveform keeps a leftover line");
    } finally {
      app.stop();
    }
  }),
);

test(
  "the timer is still shown while a turn is open",
  withClock(async ({ pass }) => {
    const app = await startApp({ routes: ROUTES, secure: true });
    try {
      await app.sampleTurn("sample-button");
      pass(SIX_SECONDS);
      await app.settle(TICK_MS);
      assert.equal(app.text("timer"), "00:06");
    } finally {
      app.stop();
    }
  }),
);

test("the timer and the engine readouts are not live regions", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    for (const id of ["timer", "engine-stt", "engine-tts"])
      assert.equal(app.byId(id).getAttribute("aria-live"), "off", `${id} would be read out as it changes`);
    // the places that must be announced stay announced
    assert.equal(app.byId("status").getAttribute("role"), "status");
    assert.equal(app.byId("toast").getAttribute("role"), "status");
    assert.equal(app.byId("error-banner").getAttribute("role"), "alert");
  } finally {
    app.stop();
  }
});

test("a partial transcript is kept out of the live region; the final text is announced once", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    const part = (name) => app.byId("transcript").querySelector(`.${name}`);
    socket.serverSend({ t: "partial", text: "बीपी", audio_ms: 300 });
    await app.settle();
    assert.equal(part("partial").textContent, "बीपी");
    assert.equal(part("partial").getAttribute("aria-hidden"), "true", "a partial would be read again at every change");
    assert.equal(part("final").textContent, "");
    socket.serverSend({ t: "final", text: "बीपी एक सौ", words: [] });
    await app.settle();
    const final = part("final");
    assert.equal(final.textContent, "बीपी एक सौ");
    assert.notEqual(final.getAttribute("aria-hidden"), "true", "the final text must be announced");
    assert.equal(part("partial").textContent, "");
    // the next partials leave the final text untouched, so it is not announced again
    socket.serverSend({ t: "partial", text: "पचास", audio_ms: 900 });
    await app.settle();
    socket.serverSend({ t: "partial", text: "पचास बटा", audio_ms: 1200 });
    await app.settle();
    assert.equal(part("final"), final, "the final text was drawn again");
    assert.equal(final.textContent, "बीपी एक सौ");
    assert.equal(app.text("transcript"), "बीपी एक सौ पचास बटा");
    assert.equal(app.byId("transcript").getAttribute("aria-live"), "polite");
  } finally {
    app.stop();
  }
});

test("the words stay on the page after the draft is made", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "turn_end", text: REPORT, reason: "silence" });
    await app.settle(SAMPLE_END_MS);
    assert.equal(app.text("transcript"), REPORT);
  } finally {
    app.stop();
  }
});
