// Drives the real page: a failed save, and a save the server refuses for a missing field, are written
// in the pinned bar, directly over the buttons she pressed, and nowhere else: the banner at the top of a page
// that is two screens long does not repeat it, and no toast does. The ids, roles and text of the notice stay.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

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
const NOT_SAVED = { status: 503, json: { error: { code: "db_unavailable" } } };
const SAVED = { status: 201, json: { id: 1, red: ["ANC_HIGH_BP"] } };
const REQUIRED = { status: 422, json: { error: { code: "missing_required", fields: ["visit_type"] } } };
const PATCH = (call) => ({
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
});
const routes = (visits) => ({
  "POST /api/extract": EXTRACT,
  "POST /api/tts": CLIP,
  "POST /api/visits": visits,
  "POST /api/reply": PATCH,
});

async function typedReport(app) {
  assert.ok(app.byId("card-alert"), "the page has no #card-alert");
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

// The alert stands first in the bar that holds the buttons of the card.
const barParts = (app) => app.byId("decision-bar").children;
const indexOfPart = (app, id) => barParts(app).findIndex((part) => part.id === id);

test("a failed save is written in the pinned bar, over the buttons, and not in the top banner", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    assert.equal(app.visible("card-alert"), false, "nothing is wrong yet");
    await app.click("confirm-button");
    assert.equal(app.state(), "review");
    assert.equal(app.text("card-alert"), HINDI["save.failed"]);
    assert.equal(app.visible("card-alert"), true);
    assert.equal(app.byId("card-alert").getAttribute("role"), "alert");
    assert.equal(app.byId("card-alert").dataset.tone, "error");
    assert.ok(app.byId("decision-bar").contains(app.byId("card-alert")), "the alert is outside the bar");
    assert.ok(
      indexOfPart(app, "card-alert") < indexOfPart(app, "confirm-button"),
      "the alert is not above the Save button",
    );
    assert.equal(app.visible("toast"), false, "no toast says it again");
    assert.notEqual(app.text("error-banner"), HINDI["save.failed"], "the banner at the top does not repeat it");
    assert.equal(app.byId("error-banner").getAttribute("role"), "alert");
    assert.equal(app.visible("record-card"), true, "the draft stays on the screen");
  } finally {
    app.stop();
  }
});

test("the last line of the record is brought above the taller bar when the page can do that, and the page does not need it to", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    const asked = [];
    app.byId("status-mirror").scrollIntoView = (options) => asked.push(options);
    await app.click("confirm-button");
    assert.deepEqual(asked, [{ block: "nearest" }]);
  } finally {
    app.stop();
  }
});

test("an edit takes the alert down from the bar", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.visible("card-alert"), true);
    app.type("typed-input", "नहीं, फ़ॉलो-अप परसों");
    await app.click("typed-submit");
    assert.equal(app.visible("card-alert"), false);
    assert.equal(app.text("card-alert"), "");
    assert.notEqual(app.text("error-banner"), HINDI["save.failed"]);
  } finally {
    app.stop();
  }
});

test("a save that works the second time takes the alert down", async () => {
  const answers = [NOT_SAVED, SAVED];
  const app = await startApp({ routes: routes(() => answers.shift()) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.visible("card-alert"), true);
    await app.click("confirm-button");
    assert.equal(app.state(), "saved");
    assert.equal(app.text("card-alert"), "");
    assert.equal(app.byId("card-alert").hidden, true);
    assert.notEqual(app.text("error-banner"), HINDI["save.failed"]);
  } finally {
    app.stop();
  }
});

test("a cancelled draft leaves no alert behind for the next one", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    await app.click("cancel-draft");
    assert.equal(app.byId("card-alert").hidden, true);
    await typedReport(app);
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.visible("card-alert"), false, "the next draft starts with the old failure on it");
  } finally {
    app.stop();
  }
});

test("a save refused for a missing field says so in the card, and the toast and the amber row stay", async () => {
  const app = await startApp({ routes: routes(REQUIRED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.text("card-alert"), HINDI["field.required"]);
    assert.equal(app.visible("card-alert"), true);
    assert.equal(app.byId("card-alert").dataset.tone, "warn", "a refusal is not a failure to save");
    assert.equal(app.text("toast"), HINDI["field.required"]);
    assert.equal(app.byId("toast").getAttribute("role"), "status");
    assert.equal(app.byId("record-visit_type").dataset.status, "amber");
    // the banner may hold the standing notice about the microphone; a refusal does not write to it
    assert.notEqual(app.text("error-banner"), HINDI["field.required"], "a refusal does not use the banner");
    assert.notEqual(app.text("error-banner"), HINDI["save.failed"]);
    app.type("typed-input", "नहीं, फ़ॉलो-अप परसों");
    await app.click("typed-submit");
    assert.equal(app.visible("card-alert"), false, "an edit takes the refusal down");
  } finally {
    app.stop();
  }
});
