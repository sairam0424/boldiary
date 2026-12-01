// Drives the real page into its fault notices and out of them again. An error notice always shows the way
// on: the banner (engine did not start, link lost, microphone blocked) has a button that moves the focus
// to the typed box, and the alert of a failed save, in the pinned bar, has a button that saves again. The banner
// does not repeat the failed save; a banner that does carry its words has a button that saves again as well,
// as typing is no way on from that. The status strip is told, by data-fault on the body, that a fault is on
// the screen, so its ready cue is not drawn green.
import assert from "node:assert/strict";
import { test } from "node:test";
import { showError } from "../../app/static/modules/ui.js";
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
const ENGINE_DOWN = { status: 503, json: { error: { code: "stt_down" } } };
const routes = (visits) => ({
  "POST /api/extract": EXTRACT,
  "POST /api/tts": CLIP,
  "POST /api/visits": visits,
});

const fault = (app) => app.doc.body.dataset.fault;
const saves = (app) => app.net.calls.filter((call) => call.method === "POST" && call.url === "/api/visits");

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

test("a page whose engine did not start says so, and its button moves the focus to the typed box", async () => {
  const app = await startApp({ routes: { "GET /api/status": ENGINE_DOWN } });
  try {
    assert.equal(app.text("error-banner"), HINDI["status.error"]);
    assert.equal(app.byId("error-banner").dataset.tone, "error");
    assert.equal(fault(app), "true");
    const asked = [];
    app.byId("typed-input").scrollIntoView = (options) => asked.push(options);
    const button = app.byId("error-action");
    assert.ok(button, "the page has no #error-action");
    assert.equal(button.localName, "button");
    await app.click("error-action");
    assert.equal(app.focusedId(), "typed-input");
    assert.deepEqual(asked, [{ block: "center" }], "the box is brought into view");
  } finally {
    app.stop();
  }
});

test("the box the button leads to works at once: a report typed there makes a draft", async () => {
  const app = await startApp({ routes: { ...routes(SAVED), "GET /api/status": ENGINE_DOWN } });
  try {
    await app.click("error-action");
    assert.equal(app.focusedId(), "typed-input");
    await typedReport(app);
    assert.equal(app.visible("record-card"), true);
    assert.equal(app.visible("error-banner"), false, "the draft made the old message untrue");
    assert.equal(fault(app), "false", "and nothing is left of the fault");
  } finally {
    app.stop();
  }
});

test("a lost link is a fault until the next draft takes it down", async () => {
  const app = await startApp({ routes: routes(SAVED), secure: true });
  try {
    const socket = await app.sampleTurn("sample-button");
    socket.serverSend({ t: "error", code: "idle", msg: "no audio", fatal: true });
    socket.serverClose(1000);
    await app.settle();
    assert.equal(app.text("error-banner"), HINDI["ws.lost"]);
    assert.equal(fault(app), "true");
    await typedReport(app);
    assert.equal(app.visible("error-banner"), false);
    assert.equal(fault(app), "false");
  } finally {
    app.stop();
  }
});

test("a notice that only warns, and a toast, are not faults", async () => {
  const app = await startApp({ routes: routes(SAVED) });
  try {
    assert.equal(app.text("error-banner"), HINDI["mic.insecure"]);
    assert.equal(app.byId("error-banner").dataset.tone, "warn");
    assert.equal(fault(app), "false", "no microphone here is advice, not a fault");
    await app.click("typed-submit");
    assert.equal(app.text("toast"), HINDI["typed.empty"]);
    assert.equal(fault(app), "false", "a toast is not a fault");
  } finally {
    app.stop();
  }
});

test("a failed save is a fault, and the button in the card saves again", async () => {
  const answers = [NOT_SAVED, SAVED];
  const app = await startApp({ routes: routes(() => answers.shift()) });
  try {
    await typedReport(app);
    assert.equal(fault(app), "false", "nothing is wrong yet");
    await app.click("confirm-button");
    assert.equal(app.visible("card-alert"), true);
    assert.equal(app.byId("card-alert").dataset.tone, "error");
    assert.equal(fault(app), "true");
    assert.equal(saves(app).length, 1);
    const retry = app.byId("save-retry");
    assert.ok(retry, "the page has no #save-retry");
    assert.equal(retry.localName, "button");
    await app.click("save-retry");
    assert.equal(saves(app).length, 2, "the button sent the save again");
    assert.deepEqual(saves(app)[1].body, saves(app)[0].body, "the same visit, not another");
    assert.equal(app.state(), "saved");
    assert.equal(app.byId("card-alert").hidden, true);
    assert.notEqual(app.byId("error-banner").dataset.tone, "error", "no fault is left in the banner");
    assert.equal(fault(app), "false");
  } finally {
    app.stop();
  }
});

test("a save that fails again leaves the alert and its button where they were", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    await app.click("save-retry");
    assert.equal(saves(app).length, 2);
    assert.equal(app.state(), "review");
    assert.equal(app.text("card-alert"), HINDI["save.failed"]);
    assert.equal(app.visible("card-alert"), true);
    assert.equal(app.byId("card-alert").dataset.tone, "error");
    assert.equal(fault(app), "true");
    assert.equal(app.visible("record-card"), true, "the draft is still on the screen");
  } finally {
    app.stop();
  }
});

test("the alert's button sends one save for one press, even while the first is still out", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    app.byId("save-retry").click();
    app.byId("save-retry").click();
    await app.settle();
    assert.equal(saves(app).length, 2, "the first failure and one retry");
  } finally {
    app.stop();
  }
});

test("cancelling or editing the draft takes the fault down with the alert", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(fault(app), "true");
    await app.click("cancel-draft");
    assert.equal(fault(app), "false");
  } finally {
    app.stop();
  }
});

test("a save refused for a missing field is advice, not a fault", async () => {
  const app = await startApp({ routes: routes(REQUIRED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.byId("card-alert").dataset.tone, "warn");
    assert.equal(fault(app), "false");
  } finally {
    app.stop();
  }
});

test("the banner does not repeat a failed save: the notice in the bar is its one place", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    assert.equal(app.visible("card-alert"), true);
    assert.notEqual(app.text("error-banner"), HINDI["save.failed"]);
    assert.equal(app.visible("toast"), false);
  } finally {
    app.stop();
  }
});

test("a banner that carries the words of a failed save has a button that saves again, not one for typing", async () => {
  const answers = [NOT_SAVED, SAVED];
  const app = await startApp({ routes: routes(() => answers.shift()) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    showError(HINDI["save.failed"]); // what a caller outside the page's own save path may still write
    assert.equal(app.text("error-banner"), HINDI["save.failed"]);
    const button = app.byId("error-action");
    assert.equal(button.dataset.next, "save");
    assert.equal(button.querySelector("span").textContent, "फिर से सेव कीजिए");
    assert.notEqual(app.focusedId(), "typed-input");
    await app.click("error-action");
    assert.equal(saves(app).length, 2, "the banner's button sent the save again");
    assert.deepEqual(saves(app)[1].body, saves(app)[0].body, "the same visit, not another");
    assert.notEqual(app.focusedId(), "typed-input", "it did not take her to the typed box");
    assert.equal(app.state(), "saved");
    assert.equal(app.byId("card-alert").hidden, true);
  } finally {
    app.stop();
  }
});

test("a failed save brings the last line of the record above the taller bar and does not drag her down to the banner", async () => {
  const app = await startApp({ routes: routes(NOT_SAVED) });
  try {
    await typedReport(app);
    const asked = [];
    app.byId("error-banner").scrollIntoView = (options) => asked.push(["error-banner", options]);
    app.byId("error-action").scrollIntoView = (options) => asked.push(["error-action", options]);
    app.byId("status-mirror").scrollIntoView = (options) => asked.push(["status-mirror", options]);
    await app.click("confirm-button");
    assert.deepEqual(asked, [["status-mirror", { block: "nearest" }]]);
  } finally {
    app.stop();
  }
});

test("the banner's button says what the typed box says: after a draft it asks for the change", async () => {
  const app = await startApp({ routes: { ...routes(SAVED), "GET /api/status": ENGINE_DOWN } });
  try {
    const words = () => app.byId("error-action").querySelector("span").textContent;
    assert.equal(words(), HINDI["typed.label"]);
    await typedReport(app);
    showError(HINDI["ws.lost"]); // what the page's own error paths write, with the page's own document
    assert.equal(app.byId("error-action").dataset.next, "type");
    assert.equal(words(), HINDI["typed.label_change"], "a draft is open: the box is for the change");
  } finally {
    app.stop();
  }
});
