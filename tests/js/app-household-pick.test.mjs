// Drives the real page: a household card picked after the report was made must not bring back an old
// read-back that names the previous person or an old value.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, gated, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
const OLD_SENTENCE = "सुनीता देवी, बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const SUNITA = { value: { id: "B07", name: "सुनीता देवी", score: 1 }, source_quote: "सुनीता देवी", uncertain: false, origin: "speech" };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN], beneficiary: SUNITA }),
    readback_hi: OLD_SENTENCE,
    red: ["ANC_HIGH_BP"],
    missing: ["visit_type"],
  },
};
const ROUTES = { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP };

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

test("a card picked before the read-back starts: it never starts, and the card shows the new name", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await typedReport(app);
    assert.equal(app.text("readback-text"), OLD_SENTENCE);
    await app.pickHousehold("B03");
    assert.equal(app.byId("record-beneficiary").dataset.value, "B03");
    assert.equal(app.state(), "review");
    await app.settle(AUTO_READBACK_MS * 3);
    assert.equal(app.audio().sources.length, 0, "an old clip played");
    assert.equal(app.speech.utterances.length, 0, "the old sentence was spoken");
    assert.equal(app.state(), "review");
    assert.equal(app.text("readback-text"), "", "the old sentence stays on screen");
    assert.equal(app.visible("readback-play"), false, "Listen would play the old sentence");
    assert.equal(app.status(), HINDI["confirm.buttons"], "the line must not say listen: nothing is read");
    assert.equal(app.visible("confirm-button"), true);
    assert.equal(app.visible("correct-button"), true);
    assert.equal(app.visible("danger-banner"), true);
  } finally {
    app.stop();
  }
});

test("a card picked while the old read-back is playing stops it and nothing replays", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    const [first] = app.audio().sources;
    assert.equal(first.started, 1);
    assert.equal(app.state(), "readback");
    await app.pickHousehold("B03");
    assert.equal(first.stopped, 1, "the old clip kept playing");
    await app.settle(AUTO_READBACK_MS * 3);
    assert.equal(app.audio().sources.length, 1, "a second read-back started");
    assert.equal(app.state(), "review");
  } finally {
    app.stop();
  }
});

test("a card picked while the clip is still being made: the clip plays nothing when it arrives", async () => {
  const slow = gated(CLIP);
  const app = await startApp({ routes: { ...ROUTES, "POST /api/tts": slow.route } });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.state(), "readback");
    await app.pickHousehold("B03");
    slow.open();
    await app.settle(AUTO_READBACK_MS * 3);
    assert.equal(app.audio().sources.length, 0, "a stale clip played");
    assert.equal(app.speech.utterances.length, 0);
    assert.equal(app.state(), "review");
  } finally {
    app.stop();
  }
});

test("a card picked while waiting for a yes: the wait ends and nothing replays", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    app.audio().sources[0].onended();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    await app.pickHousehold("B03");
    await app.settle(AUTO_READBACK_MS * 3);
    assert.equal(app.audio().sources.length, 1);
    assert.equal(app.state(), "review");
  } finally {
    app.stop();
  }
});

test("putting the card down again does not bring the old sentence back either", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await typedReport(app);
    await app.pickHousehold("B03");
    await app.pickHousehold("B03");
    assert.equal(app.byId("record-beneficiary").dataset.value, "B07", "the heard name comes back");
    await app.settle(AUTO_READBACK_MS * 3);
    assert.equal(app.audio().sources.length, 0);
    assert.equal(app.text("readback-text"), "");
    assert.equal(app.visible("readback-play"), false);
  } finally {
    app.stop();
  }
});

test("a card tapped while the report is being made is applied to it and the old sentence is dropped", async () => {
  const slow = gated(EXTRACT.json);
  const app = await startApp({
    routes: { ...ROUTES, "POST /api/extract": async () => ({ json: await slow.route() }) },
  });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.state(), "thinking");
    await app.pickHousehold("B03");
    slow.open();
    await app.settle(AUTO_READBACK_MS * 3);
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.byId("record-beneficiary").dataset.value, "B03");
    assert.equal(app.text("readback-text"), "");
    assert.equal(app.audio().sources.length, 0);
    assert.equal(app.state(), "review");
  } finally {
    app.stop();
  }
});

test("a card put down that had changed nothing leaves the read-back alone", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await app.pickHousehold("B03");
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.settle(AUTO_READBACK_MS);
    const [clip] = app.audio().sources;
    assert.equal(clip.started, 1);
    assert.equal(app.state(), "readback");
    // the name in this draft was heard, not put there by the card, so putting the card down changes nothing
    await app.pickHousehold("B03");
    assert.equal(clip.stopped, 0, "the read-back was cut off for nothing");
    assert.equal(app.state(), "readback");
    assert.equal(app.text("readback-text"), OLD_SENTENCE);
    assert.equal(app.visible("readback-play"), true);
  } finally {
    app.stop();
  }
});
