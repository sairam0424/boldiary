// Drives the real page: while a visit is being saved the status line, and its copy above the Save button,
// say that it is being saved, so a slow network does not look like a button that did nothing. A second press
// while the save is out sends nothing. How the save ends is told by the same words as before.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, gated, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
    red: ["ANC_HIGH_BP"],
    missing: ["visit_type"],
  },
};
const SAVED = { status: 201, json: { id: 1, red: ["ANC_HIGH_BP"] } };
const NOT_SAVED = { status: 503, json: { error: { code: "db_unavailable" } } };
const REQUIRED = { status: 422, json: { error: { code: "missing_required", fields: ["visit_type"] } } };

const visitPosts = (app) => app.net.calls.filter((call) => call.method === "POST" && call.url === "/api/visits");

// A typed report made into a draft, with the save held back until the test opens the gate.
async function startWithHeldSave(held) {
  const app = await startApp({
    routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP, "POST /api/visits": held.route },
    secure: true,
  });
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
  assert.equal(app.visible("record-card"), true);
  return app;
}

test("while the save is out the status line and the line over Save say it is being saved", async () => {
  const held = gated(SAVED);
  const app = await startWithHeldSave(held);
  try {
    assert.notEqual(app.status(), HINDI["save.working"], "nothing is being saved yet");
    await app.click("confirm-button");
    assert.equal(visitPosts(app).length, 1);
    assert.equal(app.status(), HINDI["save.working"]);
    assert.equal(app.text("status-mirror"), HINDI["save.working"]);
    assert.equal(app.byId("confirm-button").disabled, false, "the button is not taken from her while it waits");
  } finally {
    held.open();
    await app.settle();
    app.stop();
  }
});

test("a second press while the save is out sends nothing, and the save then ends as saved", async () => {
  const held = gated(SAVED);
  const app = await startWithHeldSave(held);
  try {
    await app.click("confirm-button");
    await app.click("confirm-button");
    assert.equal(visitPosts(app).length, 1, "one press, one request");
    held.open();
    await app.settle();
    assert.equal(visitPosts(app).length, 1);
    assert.equal(app.state(), "saved");
    assert.equal(app.status(), HINDI["save.done"]);
    assert.equal(app.text("status-mirror"), HINDI["save.done"]);
  } finally {
    app.stop();
  }
});

test("a save the server cannot make ends in review with the failure told, and the saving line is gone", async () => {
  const held = gated(NOT_SAVED);
  const app = await startWithHeldSave(held);
  try {
    await app.click("confirm-button");
    assert.equal(app.status(), HINDI["save.working"]);
    held.open();
    await app.settle();
    assert.equal(app.state(), "review");
    assert.equal(app.text("card-alert"), HINDI["save.failed"]);
    assert.equal(app.byId("card-alert").dataset.tone, "error");
    assert.notEqual(app.status(), HINDI["save.working"]);
    assert.notEqual(app.text("status-mirror"), HINDI["save.working"]);
  } finally {
    app.stop();
  }
});

test("a save the server refuses for a missing field ends awaiting the answer, and the saving line is gone", async () => {
  const held = gated(REQUIRED);
  const app = await startWithHeldSave(held);
  try {
    await app.click("confirm-button");
    assert.equal(app.status(), HINDI["save.working"]);
    held.open();
    await app.settle();
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.text("card-alert"), HINDI["field.required"]);
    assert.equal(app.byId("card-alert").dataset.tone, "warn");
    assert.equal(app.status(), HINDI["confirm.buttons"]);
    assert.equal(app.text("status-mirror"), HINDI["confirm.buttons"]);
  } finally {
    app.stop();
  }
});

// She can press Cancel while the save is out. The answer then comes back to a page with no draft, and the
// saving line must not outlive it: every way the save can end draws the status line again.
async function cancelWhileSaving(held) {
  const app = await startWithHeldSave(held);
  await app.click("confirm-button");
  assert.equal(app.status(), HINDI["save.working"]);
  await app.click("cancel-draft");
  held.open();
  await app.settle();
  return app;
}

test("Cancel while the save is out, then a refusal for a missing field: the saving line is gone and the idle line is back", async () => {
  const app = await cancelWhileSaving(gated(REQUIRED));
  try {
    assert.equal(app.state(), "idle");
    assert.notEqual(app.status(), HINDI["save.working"]);
    assert.equal(app.status(), HINDI["status.ready"]);
    assert.equal(app.text("status-mirror"), app.status());
  } finally {
    app.stop();
  }
});

test("Cancel while the save is out, then the server cannot save: the saving line is gone", async () => {
  const app = await cancelWhileSaving(gated(NOT_SAVED));
  try {
    assert.notEqual(app.status(), HINDI["save.working"]);
    assert.equal(app.text("status-mirror"), app.status());
  } finally {
    app.stop();
  }
});

test("Cancel while the save is out, then the save works: the page ends saved", async () => {
  const app = await cancelWhileSaving(gated(SAVED));
  try {
    assert.equal(app.state(), "saved");
    assert.equal(app.status(), HINDI["save.done"]);
    assert.equal(app.text("status-mirror"), HINDI["save.done"]);
  } finally {
    app.stop();
  }
});
