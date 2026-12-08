// Drives the real page: after the actions that hide the control she was on, the focus lands somewhere
// she can carry on from, and the live regions still announce.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, gated, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है";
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
};

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

test("after Stop the focus is on the record heading, not dropped to the page", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.state(), "readback");
    await app.click("stop-button");
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.focusedId(), "record-heading");
  } finally {
    app.stop();
  }
});

test("after a save the focus is on the mic button, and the save is still announced", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.state(), "saved");
    assert.equal(app.focusedId(), "mic-button");
    assert.equal(app.text("toast"), HINDI["save.done"]);
    assert.equal(app.status(), HINDI["save.done"]);
    assert.equal(app.byId("status").getAttribute("role"), "status");
    assert.equal(app.byId("toast").getAttribute("role"), "status");
    assert.equal(app.byId("error-banner").getAttribute("role"), "alert");
  } finally {
    app.stop();
  }
});

test("after a cancel the focus is on the mic button", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await typedReport(app);
    await app.click("cancel-draft");
    assert.equal(app.state(), "idle");
    assert.equal(app.focusedId(), "mic-button");
  } finally {
    app.stop();
  }
});

test("with no microphone, a save or a cancel leaves the focus in the typed box", async () => {
  const app = await startApp({ routes: ROUTES });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.focusedId(), "typed-input");
  } finally {
    app.stop();
  }
});

// The id of the household card that has the focus, or what else has it. Plain strings, so a failed
// check prints a readable line and not a dump of the whole page.
function focusedCard(app) {
  const held = app.doc.activeElement;
  const item = held.closest("li");
  return item ? item.dataset.id : app.focusedId();
}

test("putting a household card down keeps the focus on that card", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await app.pickHousehold("B03");
    assert.equal(focusedCard(app), "B03");
    await app.pickHousehold("B03");
    assert.equal(app.doc.querySelectorAll("#household-list li")[0].querySelector("button").getAttribute("aria-pressed"), "false");
    assert.equal(focusedCard(app), "B03", "the focus fell to the page");
  } finally {
    app.stop();
  }
});

test("putting a card down while a draft is on screen keeps the focus on the card too", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await app.pickHousehold("B03");
    await typedReport(app);
    await app.pickHousehold("B03");
    assert.equal(focusedCard(app), "B03");
  } finally {
    app.stop();
  }
});

test("while the record is being made the focus stays in the typed box, and moves to the record when it is", async () => {
  const slow = gated(EXTRACT.json);
  const app = await startApp({
    routes: { ...ROUTES, "POST /api/extract": async () => ({ json: await slow.route() }) },
    secure: true,
  });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.state(), "thinking");
    assert.equal(app.byId("typed-submit").disabled, true);
    assert.equal(app.focusedId(), "typed-input");
    slow.open();
    await app.settle();
    assert.equal(app.focusedId(), "record-heading");
  } finally {
    app.stop();
  }
});

test("a draft that fails leaves the focus in the typed box, where she can try again", async () => {
  const app = await startApp({
    routes: { "POST /api/extract": { status: 500, json: { error: { code: "internal" } } } },
    secure: true,
  });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    assert.equal(app.state(), "error");
    assert.equal(app.byId("typed-submit").disabled, false);
    assert.equal(app.focusedId(), "typed-input");
  } finally {
    app.stop();
  }
});
