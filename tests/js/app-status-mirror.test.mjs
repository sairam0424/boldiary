// The card repeats the status line in one aria-hidden line just above the decision bar, so the instruction is
// where she is looking. The real #status stays the live region; the mirror only copies its text.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as ui from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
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
const ROUTES = { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP };

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

test("the mirror sits in the card just above the decision bar, and is hidden from assistive technology", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    const mirror = app.byId("status-mirror");
    assert.ok(mirror, "the page has no #status-mirror");
    assert.equal(mirror.getAttribute("aria-hidden"), "true");
    assert.equal(mirror.getAttribute("role"), null);
    const card = app.byId("record-card");
    assert.equal(mirror.parentNode.id, "record-card");
    const ids = card.children.map((child) => child.id);
    const at = ids.indexOf("status-mirror");
    assert.deepEqual(ids.slice(at, at + 2), ["status-mirror", "decision-bar"]);
    assert.equal(app.byId("decision-bar").contains(mirror), false, "the pinned bar does not hold the mirror");
    const inBar = app.byId("decision-bar").children.map((child) => child.id);
    assert.deepEqual(inBar, ["card-alert", "save-retry", "open-items", "confirm-button"], "the notice stands over Save");
    assert.equal(app.byId("status").getAttribute("role"), "status", "the real line is still the live region");
  } finally {
    app.stop();
  }
});

test("once the draft is on the page the mirror says what the status line says", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await typedReport(app);
    assert.equal(app.state(), "review");
    assert.equal(app.text("status"), HINDI["readback.title"]);
    assert.equal(app.text("status-mirror"), app.text("status"));
  } finally {
    app.stop();
  }
});

test("the mirror follows every change of the status line", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    await typedReport(app);
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.state(), "readback");
    assert.equal(app.text("status-mirror"), app.text("status"));
    await app.click("stop-button");
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.text("status"), HINDI["confirm.buttons"]);
    assert.equal(app.text("status-mirror"), HINDI["confirm.buttons"]);
  } finally {
    app.stop();
  }
});

test("the mirror is copied as text, so a status that holds markup can never become markup", async () => {
  const app = await startApp({ routes: ROUTES, secure: true });
  try {
    ui.setStatusMirror("<img src=x>");
    assert.equal(app.text("status-mirror"), "<img src=x>");
    assert.equal(app.byId("status-mirror").children.length, 0);
  } finally {
    app.stop();
  }
});

test("a page without the mirror line is not an error", () => {
  const doc = new FakeDocument(INDEX);
  const mirror = doc.getElementById("status-mirror");
  mirror?.parentNode.replaceChildren();
  globalThis.document = doc;
  try {
    assert.equal(doc.getElementById("status-mirror"), null);
    assert.doesNotThrow(() => ui.setStatusMirror("कुछ भी"));
  } finally {
    delete globalThis.document;
  }
});
