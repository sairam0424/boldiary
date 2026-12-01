// Drives the real page through a successful save: the confirmation is a toast with the tone "ok" that names
// the household (so it never repeats the footer's "saved" word for word), it stands about six seconds, and the
// household's done chip is outlined once and the outline goes by itself. A failed save leaves no toast and no
// outline behind. The fake DOM has no layout, so where the toast stands is the style sheet's job (the browser
// tests of tests/e2e/test_ui_state_notices.py).
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ बीस बटा अस्सी है";
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const LAXMI = { id: "B03", name: "लक्ष्मी देवी" };
const EXTRACT = {
  json: {
    record: recordOf({
      beneficiary: { value: LAXMI, source_quote: null, uncertain: false, origin: "card" },
      visit_type: { value: "antenatal", source_quote: null, uncertain: false, origin: "card" },
      bp: { value: { sys: 120, dia: 80 }, source_quote: "एक सौ बीस बटा अस्सी", uncertain: false, origin: "speech" },
    }),
    readback_hi: "बीपी एक सौ बीस बटा अस्सी",
    red: [],
    missing: [],
  },
};
const SAVED = { status: 201, json: { id: 1, red: [] } };
const NOT_SAVED = { status: 503, json: { error: { code: "db_unavailable" } } };
const TODAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
const VISIT = {
  id: "v1", beneficiary_id: "B03", beneficiary_name: "लक्ष्मी देवी", visit_date: TODAY,
  created_at: `${TODAY}T11:42:00+05:30`, corrections: 0, confirmed_via: "button",
  record: { bp: { value: { sys: 120, dia: 80 } } }, danger: [],
};
const FLASH_MS = 1600;
const SAVED_TOAST_MS = 6000;

function routes(post) {
  let saved = false;
  return {
    "POST /api/extract": EXTRACT,
    "POST /api/tts": CLIP,
    "POST /api/visits": () => {
      const answer = post();
      saved = answer === SAVED;
      return answer;
    },
    "GET /api/visits": () => ({ json: saved ? [VISIT] : [] }),
  };
}

const doneChip = (app) =>
  app.doc
    .querySelectorAll("#household-list li")
    .find((item) => item.dataset.id === "B03")
    ?.querySelectorAll(".chip")
    .find((chip) => chip.dataset.kind === "done");

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

test("a saved visit is a toast of the tone ok that names the household", async () => {
  const app = await startApp({ routes: routes(() => SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    await app.settle();
    assert.equal(app.state(), "saved");
    assert.equal(app.byId("toast").dataset.tone, "ok");
    assert.equal(app.text("toast"), `${HINDI["save.done"]}: लक्ष्मी देवी`);
    assert.notEqual(app.text("toast"), app.text("status"), "the footer says the same words: the toast says more");
    assert.equal(app.visible("toast"), true);
  } finally {
    app.stop();
  }
});

test("the toast of a save goes by itself after about six seconds", async () => {
  const app = await startApp({ routes: routes(() => SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    await app.settle(SAVED_TOAST_MS - 100);
    assert.equal(app.visible("toast"), true, "still up a moment before");
    await app.settle(200);
    assert.equal(app.visible("toast"), false);
  } finally {
    app.stop();
  }
});

test("the household's done chip is outlined once, and the outline goes by itself", async () => {
  const app = await startApp({ routes: routes(() => SAVED) });
  try {
    await typedReport(app);
    assert.equal(doneChip(app) ?? null, null, "nothing is done before the save");
    await app.click("confirm-button");
    await app.settle();
    const chip = doneChip(app);
    assert.ok(chip, "the household has no done chip");
    assert.equal(chip.classList.contains("flash"), true, "the chip is outlined");
    await app.settle(FLASH_MS + 100);
    assert.equal(doneChip(app).classList.contains("flash"), false, "the outline went");
  } finally {
    app.stop();
  }
});

test("a failed save has no toast and outlines nothing", async () => {
  const app = await startApp({ routes: routes(() => NOT_SAVED) });
  try {
    await typedReport(app);
    await app.click("confirm-button");
    await app.settle();
    assert.equal(app.visible("toast"), false);
    assert.equal(doneChip(app) ?? null, null);
    assert.equal(app.doc.querySelectorAll(".flash").length, 0);
  } finally {
    app.stop();
  }
});
