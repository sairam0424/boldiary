// Drives the real page through a real-shaped save: the server answers the save with the id of the visit it made,
// and the page outlines the card of THAT visit in the list of saved records (together with the household's done
// chip), not the first card of the list and not one of another visit. A failed save outlines nothing.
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
const TODAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
const visit = (id, name, householdId = "B03") => ({
  id,
  beneficiary_id: householdId,
  beneficiary_name: name,
  visit_date: TODAY,
  created_at: `${TODAY}T11:42:00+05:30`,
  corrections: 0,
  confirmed_via: "button",
  record: { bp: { value: { sys: 120, dia: 80 } } },
  danger: [],
});
const EARLIER = { ...visit("v-old", "सुनीता देवी", "B07"), visit_date: "2020-01-01" }; // not today: no done chip for it
const FLASH_MS = 1600;

function routes({ answer, listed }) {
  let saved = false;
  return {
    "POST /api/extract": EXTRACT,
    "POST /api/tts": CLIP,
    "POST /api/visits": () => {
      saved = answer.status === 201;
      return answer;
    },
    // newest first, as the server lists them
    "GET /api/visits": () => ({ json: saved ? listed : [EARLIER] }),
  };
}

async function save(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
  await app.click("confirm-button");
  await app.settle();
}

const cards = (app) => app.doc.querySelectorAll('#saved-list [data-testid="saved-item"]');
const flashed = (app) => cards(app).filter((card) => card.classList.contains("flash")).map((card) => card.dataset.id);

test("each saved row carries the id of its visit", async () => {
  const app = await startApp({
    routes: routes({ answer: { status: 201, json: { id: "v-new", red: [] } }, listed: [visit("v-new", "लक्ष्मी देवी"), EARLIER] }),
  });
  try {
    await save(app);
    assert.deepEqual(cards(app).map((card) => card.dataset.id), ["v-new", "v-old"]);
  } finally {
    app.stop();
  }
});

test("the card of the visit that was just saved is outlined, and the outline goes by itself", async () => {
  const app = await startApp({
    routes: routes({ answer: { status: 201, json: { id: "v-new", red: [] } }, listed: [visit("v-new", "लक्ष्मी देवी"), EARLIER] }),
  });
  try {
    await save(app);
    assert.deepEqual(flashed(app), ["v-new"]);
    await app.settle(FLASH_MS + 100);
    assert.deepEqual(flashed(app), []);
  } finally {
    app.stop();
  }
});

test("the card is the one the server named, even when it is not the first of the list", async () => {
  const app = await startApp({
    routes: routes({
      answer: { status: 201, json: { id: "v-new", red: [] } },
      listed: [visit("v-later", "सुनीता देवी", "B07"), visit("v-new", "लक्ष्मी देवी"), EARLIER],
    }),
  });
  try {
    await save(app);
    assert.deepEqual(flashed(app), ["v-new"], "not the first card, which is another visit");
  } finally {
    app.stop();
  }
});

test("only the household that was saved gets the done chip: the other keeps its due chip", async () => {
  const app = await startApp({
    routes: routes({ answer: { status: 201, json: { id: "v-new", red: [] } }, listed: [visit("v-new", "लक्ष्मी देवी"), EARLIER] }),
  });
  try {
    await save(app);
    const kindsOf = (id) =>
      app.doc
        .querySelectorAll("#household-list li")
        .find((item) => item.dataset.id === id)
        .querySelectorAll(".chip")
        .map((chip) => chip.dataset.kind);
    assert.deepEqual(kindsOf("B03"), ["done"]);
    assert.equal(
      app.doc.querySelectorAll("#household-list li").find((item) => item.dataset.id === "B03").querySelector(".chip").textContent,
      HINDI["household.done"],
    );
    assert.deepEqual(kindsOf("B07"), ["due"], "the other household is not the one that was saved");
  } finally {
    app.stop();
  }
});

test("a visit id that the list does not have outlines no card (the list could not be read again)", async () => {
  const app = await startApp({
    routes: routes({ answer: { status: 201, json: { id: "v-missing", red: [] } }, listed: [visit("v-new", "लक्ष्मी देवी"), EARLIER] }),
  });
  try {
    await save(app);
    assert.deepEqual(flashed(app), []);
  } finally {
    app.stop();
  }
});

test("a failed save outlines no card", async () => {
  const app = await startApp({
    routes: routes({ answer: { status: 503, json: { error: { code: "db_unavailable" } } }, listed: [] }),
  });
  try {
    await save(app);
    assert.deepEqual(flashed(app), []);
  } finally {
    app.stop();
  }
});
