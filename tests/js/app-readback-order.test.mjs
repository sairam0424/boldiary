// Drives the real page: the record and the red banner come first, the read-back clip follows.
import assert from "node:assert/strict";
import { test } from "node:test";
import { RED_SIGN, gated, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const READBACK = "लक्ष्मी देवी, बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: READBACK,
    red: ["ANC_HIGH_BP"],
    missing: ["beneficiary", "visit_type"],
  },
};

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

test("the record and the red banner show while the read-back clip is still being made", async () => {
  const slow = gated(CLIP);
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": slow.route } });
  try {
    await typedReport(app);
    assert.equal(app.visible("record-card"), true, "the card waits for the clip");
    assert.equal(app.visible("danger-banner"), true, "the banner waits for the clip");
    assert.equal(app.text("readback-text"), READBACK);
    assert.equal(app.state(), "review");
    assert.equal(app.net.calls.at(-1).url, "/api/tts", "the clip is requested at once, in parallel");
    assert.deepEqual(app.states.slice(-2), ["thinking", "review"]);
  } finally {
    app.stop();
  }
});

test("the read-back waits for its clip at play time, and Stop in that wait sticks", async () => {
  const slow = gated(CLIP);
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": slow.route } });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.state(), "readback");
    assert.equal(app.audio().sources.length, 0, "no sound before the clip is ready");
    await app.click("stop-button");
    slow.open();
    await app.settle();
    assert.equal(app.audio().sources.length, 0, "a clip that arrives after Stop does not play");
    assert.equal(app.speech.utterances.length, 0);
    assert.equal(app.state(), "awaiting-confirm");
  } finally {
    app.stop();
  }
});

test("a clip that is ready plays at the usual time, in the usual order of states", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    const [source] = app.audio().sources;
    assert.equal(source.started, 1);
    assert.equal(app.state(), "readback");
    source.onended();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.deepEqual(app.states.slice(-4), ["thinking", "review", "readback", "awaiting-confirm"]);
  } finally {
    app.stop();
  }
});

test("a clip that cannot be made falls back to the browser voice", async () => {
  const app = await startApp({
    routes: {
      "POST /api/extract": EXTRACT,
      "POST /api/tts": { status: 503, json: { error: { code: "tts_unavailable" } } },
    },
  });
  try {
    await typedReport(app);
    assert.equal(app.visible("danger-banner"), true);
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.speech.utterances.length, 1);
    assert.equal(app.speech.utterances[0].text, READBACK);
    app.speech.utterances[0].onend();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.deepEqual(app.warnings.filter((line) => line.includes("missing text key")), []);
  } finally {
    app.stop();
  }
});

test("a typed correction shows its change at once and speaks once its clip is made", async () => {
  const slow = gated(CLIP);
  const routes = {
    "POST /api/extract": EXTRACT,
    "POST /api/tts": (call) => (call.body.text === READBACK ? CLIP : slow.route()),
    "POST /api/reply": (call) => ({
      json: {
        command: { kind: "patch", ask: null, field: "follow_up_date" },
        record: {
          ...call.body.record,
          follow_up_date: { value: "2026-12-01", source_quote: "परसों", uncertain: false, origin: "correction" },
        },
        speak_text: "अगली विज़िट बदलकर परसों कर दिया",
        changed: ["follow_up_date"],
        red: [],
        missing: [],
      },
    }),
  };
  const app = await startApp({ routes });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    app.audio().sources[0].onended();
    await app.settle();
    app.type("typed-input", "नहीं, फ़ॉलो-अप परसों");
    await app.click("typed-submit");
    const row = app.byId("record-follow_up_date");
    assert.ok(row, "the change waits for its clip");
    assert.equal(row.dataset.source, "correction");
    assert.equal(row.dataset.value, "2026-12-01");
    assert.equal(app.audio().sources.length, 1, "the spoken answer is not ready yet");
    slow.open();
    await app.settle();
    assert.equal(app.audio().sources.length, 2);
  } finally {
    app.stop();
  }
});
