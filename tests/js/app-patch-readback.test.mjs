// Drives the real page: after a counted fix (a typed or spoken patch) the card must not keep the sentence
// that was read back before the fix, and Listen must not replay it. A reply that changed nothing leaves
// the sentence alone.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const OLD_SENTENCE = "ख़तरे का संकेत: तेज़ सिरदर्द। लक्ष्मी देवी, गर्भवती जाँच, आज। क्या यह सही है?";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: OLD_SENTENCE,
    red: ["ANC_HIGH_BP"],
    missing: ["visit_type"],
  },
};
const FIXED_BP = {
  value: { sys: 130, dia: 85 },
  source_quote: "एक सौ तीस बटा पचासी",
  uncertain: false,
  origin: "correction",
};
const PATCH = (call) => ({
  json: {
    command: { kind: "patch", ask: null, field: "bp" },
    record: { ...call.body.record, bp: FIXED_BP },
    speak_text: "बीपी बदलकर एक सौ तीस बटा पचासी कर दिया",
    changed: ["bp"],
    red: [],
    missing: ["visit_type"],
  },
});
const ASK_WHICH = (call) => ({
  json: {
    command: { kind: "ask", ask: "which_field" },
    record: call.body.record,
    speak_text: "",
    changed: [],
    red: [],
    missing: ["visit_type"],
  },
});
const ROUTES = {
  "POST /api/extract": EXTRACT,
  "POST /api/tts": CLIP,
  "POST /api/visits": { status: 201, json: { id: 1, red: [] } },
};

// A report that was read back and is now waiting for a yes.
async function readBackDraft(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
  await app.settle(AUTO_READBACK_MS);
  app.audio().sources[0].onended();
  await app.settle();
  assert.equal(app.state(), "awaiting-confirm");
  assert.equal(app.text("readback-text"), OLD_SENTENCE, "the draft starts with its read-back");
  assert.equal(app.visible("readback-play"), true);
}

test("after a typed fix the old sentence and Listen are gone and the status line points at the buttons", async () => {
  const app = await startApp({ routes: { ...ROUTES, "POST /api/reply": PATCH } });
  try {
    await readBackDraft(app);
    app.type("typed-input", "नहीं, बीपी एक सौ तीस बटा पचासी");
    await app.click("typed-submit");
    const row = app.byId("record-bp");
    assert.equal(row.dataset.value, "130/85", "the fix is on the card");
    assert.equal(row.dataset.source, "correction");
    assert.equal(app.text("readback-text"), "", "the card still prints the sentence from before the fix");
    // the spoken answer to the fix plays, then the page waits for her
    assert.equal(app.audio().sources.length, 2, "the answer to the fix was not spoken");
    app.audio().sources[1].onended();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.text("readback-text"), "");
    assert.equal(app.visible("readback-play"), false, "Listen would replay the sentence from before the fix");
    assert.equal(app.status(), HINDI["confirm.buttons"]);
    assert.equal(app.visible("confirm-button"), true);
    assert.equal(app.visible("correct-button"), true);
    assert.equal(app.visible("danger-banner"), true, "the danger banner stays");
  } finally {
    app.stop();
  }
});

test("the fix is still counted: the saved visit carries one correction", async () => {
  const app = await startApp({ routes: { ...ROUTES, "POST /api/reply": PATCH } });
  try {
    await readBackDraft(app);
    app.type("typed-input", "नहीं, बीपी एक सौ तीस बटा पचासी");
    await app.click("typed-submit");
    app.audio().sources[1].onended();
    await app.settle();
    await app.click("confirm-button");
    const save = app.net.calls.find((call) => call.url === "/api/visits" && call.method === "POST");
    assert.equal(save.body.corrections, 1);
    assert.equal(save.body.record.bp.value.sys, 130);
  } finally {
    app.stop();
  }
});

test("a reply that changed nothing leaves the sentence and Listen alone", async () => {
  const app = await startApp({ routes: { ...ROUTES, "POST /api/reply": ASK_WHICH } });
  try {
    await readBackDraft(app);
    app.type("typed-input", "कुछ बदलिए");
    await app.click("typed-submit");
    await app.settle();
    assert.equal(app.text("readback-text"), OLD_SENTENCE);
    assert.equal(app.visible("readback-play"), true);
    assert.equal(app.state(), "awaiting-confirm");
  } finally {
    app.stop();
  }
});
