// Drives the real page: Enter in the typed box does what the send button does, and only when the button would work.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, gated, recordOf, startApp } from "./support/app-harness.mjs";
import { pressKey } from "./support/fake-dom-inputs.mjs";

const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
const CORRECTION = "नहीं, फ़ॉलो-अप परसों";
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
  "POST /api/tts": { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } },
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

const calls = (app, url) => app.net.calls.filter((call) => call.url === url);

test("the typed box asks phones for a send key", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    assert.equal(app.byId("typed-input").getAttribute("enterkeyhint"), "send");
  } finally {
    app.stop();
  }
});

test("Enter in the box makes one draft, like the button", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    const event = pressKey(app.byId("typed-input"), "Enter");
    await app.settle();
    assert.equal(event.defaultPrevented, true);
    assert.equal(calls(app, "/api/extract").length, 1);
    assert.equal(app.visible("record-card"), true);
  } finally {
    app.stop();
  }
});

test("Shift+Enter is left alone: no send, and the new line is not cancelled", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    const event = pressKey(app.byId("typed-input"), "Enter", { shiftKey: true });
    await app.settle();
    assert.equal(event.defaultPrevented, false);
    assert.equal(calls(app, "/api/extract").length, 0);
  } finally {
    app.stop();
  }
});

test("Enter while the record is being made sends nothing more", async () => {
  const slow = gated(EXTRACT.json);
  const app = await startApp({
    routes: { ...ROUTES, "POST /api/extract": async () => ({ json: await slow.route() }) },
  });
  try {
    app.type("typed-input", REPORT);
    pressKey(app.byId("typed-input"), "Enter");
    await app.settle();
    assert.equal(app.byId("typed-submit").disabled, true);
    pressKey(app.byId("typed-input"), "Enter");
    await app.settle();
    assert.equal(calls(app, "/api/extract").length, 1);
    slow.open();
    await app.settle();
    assert.equal(calls(app, "/api/extract").length, 1);
  } finally {
    app.stop();
  }
});

test("with a draft open, Enter sends the box text as one reply", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    app.type("typed-input", CORRECTION);
    const event = pressKey(app.byId("typed-input"), "Enter");
    await app.settle();
    assert.equal(event.defaultPrevented, true);
    const replies = calls(app, "/api/reply");
    assert.equal(replies.length, 1);
    assert.equal(replies[0].body.text, CORRECTION);
    assert.equal(app.byId("typed-input").value, "");
  } finally {
    app.stop();
  }
});

test("Enter in an empty box says what the button says", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    const event = pressKey(app.byId("typed-input"), "Enter");
    await app.settle();
    assert.equal(event.defaultPrevented, true);
    assert.equal(app.visible("toast"), true);
    assert.equal(app.text("toast"), HINDI["typed.empty"]);
    assert.equal(calls(app, "/api/extract").length, 0);
  } finally {
    app.stop();
  }
});

test("a held Enter key: the repeats are taken, send nothing and leave the text as it is", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    app.type("typed-input", REPORT);
    const repeat = pressKey(app.byId("typed-input"), "Enter", { repeat: true });
    await app.settle();
    assert.equal(repeat.defaultPrevented, true, "no new line piles up in the box");
    assert.equal(calls(app, "/api/extract").length, 0);
    assert.equal(app.byId("typed-input").value, REPORT);
    assert.equal(app.visible("toast"), false);
  } finally {
    app.stop();
  }
});

test("a held Enter sends once: the first press sends, the repeats are only taken", async () => {
  const slow = gated(EXTRACT.json);
  const app = await startApp({
    routes: { ...ROUTES, "POST /api/extract": async () => ({ json: await slow.route() }) },
  });
  try {
    app.type("typed-input", REPORT);
    const first = pressKey(app.byId("typed-input"), "Enter");
    const repeats = [1, 2, 3].map(() => pressKey(app.byId("typed-input"), "Enter", { repeat: true }));
    await app.settle();
    assert.equal(first.defaultPrevented, true);
    assert.deepEqual(repeats.map((event) => event.defaultPrevented), [true, true, true]);
    slow.open();
    await app.settle();
    assert.equal(calls(app, "/api/extract").length, 1);
  } finally {
    app.stop();
  }
});

test("a held Shift+Enter is still a new line: only a plain held Enter is taken", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    const box = app.byId("typed-input");
    for (const init of [{ shiftKey: true }, { altKey: true }, { isComposing: true }, { keyCode: 229 }])
      assert.equal(pressKey(box, "Enter", { repeat: true, ...init }).defaultPrevented, false, JSON.stringify(init));
    assert.equal(pressKey(box, "a", { repeat: true }).defaultPrevented, false, "another held key is left alone");
  } finally {
    app.stop();
  }
});
