// Drives the real page: the typed box must not keep the last patient's words, and says what it is for.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, gated, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
const CORRECTION = "नहीं, फ़ॉलो-अप परसों";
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
const ROUTES = {
  "POST /api/extract": EXTRACT,
  "POST /api/tts": CLIP,
  "POST /api/visits": { status: 201, json: { id: 1, red: ["ANC_HIGH_BP"] } },
  "POST /api/reply": (call) => ({
    json: {
      command: { kind: "patch", ask: null, field: "follow_up_date" },
      record: {
        ...call.body.record,
        follow_up_date: { value: "2026-12-01", source_quote: "परसों", uncertain: false, origin: "correction" },
      },
      speak_text: "",
      changed: ["follow_up_date"],
      red: [],
      missing: [],
    },
  }),
};

const label = (app) => app.doc.querySelector('label[for="typed-input"]').querySelector("span").textContent;
const submitLabel = (app) => app.byId("typed-submit").querySelector("span").textContent;

test("after a draft the box is empty and is relabelled as the place to type the change", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    assert.equal(label(app), HINDI["typed.label"]);
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.byId("typed-input").value, "");
    assert.equal(label(app), HINDI["typed.label_change"]);
    assert.equal(submitLabel(app), HINDI["typed.submit_change"]);
    assert.equal(app.byId("typed-input").placeholder, HINDI["typed.placeholder_change_bp"]);
  } finally {
    app.stop();
  }
});

test("a typed correction empties the box again and keeps it labelled for changes", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    app.type("typed-input", CORRECTION);
    await app.click("typed-submit");
    assert.equal(app.byId("record-follow_up_date").dataset.value, "2026-12-01");
    assert.equal(app.byId("typed-input").value, "");
    assert.equal(label(app), HINDI["typed.label_change"]);
  } finally {
    app.stop();
  }
});

test("a draft that was saved leaves no text behind and the box is for a new report again", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    app.type("typed-input", "आधा लिखा हुआ बदलाव");
    await app.settle(AUTO_READBACK_MS);
    await app.click("confirm-button");
    assert.equal(app.state(), "saved");
    assert.equal(app.byId("typed-input").value, "");
    assert.equal(label(app), HINDI["typed.label"]);
    assert.equal(submitLabel(app), HINDI["typed.submit"]);
    assert.equal(app.byId("typed-input").placeholder, "");
  } finally {
    app.stop();
  }
});

test("a draft that was cancelled leaves no text behind either", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    app.type("typed-input", "आधा लिखा हुआ बदलाव");
    await app.click("cancel-draft");
    assert.equal(app.state(), "idle");
    assert.equal(app.byId("typed-input").value, "");
    assert.equal(label(app), HINDI["typed.label"]);
  } finally {
    app.stop();
  }
});

test("pressing the button twice makes one draft: it is off while the record is made", async () => {
  const slow = gated(EXTRACT.json);
  const app = await startApp({
    routes: { ...ROUTES, "POST /api/extract": async () => ({ json: await slow.route() }) },
  });
  try {
    app.type("typed-input", REPORT);
    app.byId("typed-submit").click();
    app.byId("typed-submit").click();
    await app.settle();
    assert.equal(app.state(), "thinking");
    assert.equal(app.byId("typed-submit").disabled, true);
    assert.equal(app.net.calls.filter((call) => call.url === "/api/extract").length, 1);
    slow.open();
    await app.settle();
    assert.equal(app.byId("typed-submit").disabled, false);
    assert.equal(app.net.calls.filter((call) => call.url === "/api/extract").length, 1);
  } finally {
    app.stop();
  }
});

test("pressing the button twice on a correction sends one reply", async () => {
  const slow = gated(null);
  const replies = [];
  const app = await startApp({
    routes: {
      ...ROUTES,
      "POST /api/reply": async (call) => {
        replies.push(call.body.text);
        await slow.route();
        return ROUTES["POST /api/reply"](call);
      },
    },
  });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    app.type("typed-input", CORRECTION);
    app.byId("typed-submit").click();
    app.byId("typed-submit").click();
    await app.settle();
    assert.equal(app.byId("typed-submit").disabled, true);
    slow.open();
    await app.settle();
    assert.deepEqual(replies, [CORRECTION]);
    assert.equal(app.byId("typed-submit").disabled, false);
  } finally {
    app.stop();
  }
});
