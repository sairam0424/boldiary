// Drives the real page: the households and the saved records are two dropdown buttons in the header. Each is a real
// button with aria-expanded and aria-controls and a count; only one is open at a time; the households close when a card
// is tapped (the focus goes to their button, which then names the household), and each closes on Escape (the focus
// returns to its button), a click outside or the focus leaving it.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HOUSEHOLDS, recordOf, startApp } from "./support/app-harness.mjs";

const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ बीस बटा अस्सी है";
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
const visit = (id) => ({
  id,
  beneficiary_id: "B03",
  beneficiary_name: LAXMI.name,
  visit_date: TODAY,
  created_at: `${TODAY}T11:42:00+05:30`,
  corrections: 0,
  confirmed_via: "button",
  record: { bp: { value: { sys: 120, dia: 80 } } },
  danger: [],
});
const FLASH_MS = 1600;

const expanded = (app, id) => app.byId(id).getAttribute("aria-expanded");
const panelOpen = (app, id) => app.byId(id).dataset.open;
const key = (app, id, name) => app.byId(id).fire("keydown", { key: name, stopPropagation() {} });

test("the households start folded, with their count on the control", async () => {
  const app = await startApp();
  try {
    assert.equal(expanded(app, "household-toggle"), "false");
    assert.equal(app.byId("household-toggle").getAttribute("aria-controls"), "household-panel");
    assert.equal(panelOpen(app, "household-panel"), "false");
    assert.equal(app.text("household-count"), String(HOUSEHOLDS.length));
    assert.equal(app.visible("household-chosen"), false, "no name until a household is picked");
  } finally {
    app.stop();
  }
});

test("the household control opens and closes its panel and keeps aria-expanded in step", async () => {
  const app = await startApp();
  try {
    await app.click("household-toggle");
    assert.equal(expanded(app, "household-toggle"), "true");
    assert.equal(panelOpen(app, "household-panel"), "true");
    await app.click("household-toggle");
    assert.equal(expanded(app, "household-toggle"), "false");
    assert.equal(panelOpen(app, "household-panel"), "false");
  } finally {
    app.stop();
  }
});

test("a tap on a card closes the list, names the household on the control and leaves the focus there", async () => {
  const app = await startApp();
  try {
    await app.click("household-toggle");
    await app.pickHousehold("B03");
    assert.equal(expanded(app, "household-toggle"), "false");
    assert.equal(app.text("household-chosen"), "लक्ष्मी देवी");
    assert.equal(app.visible("household-chosen"), true);
    assert.equal(app.focusedId(), "household-toggle");
    await app.click("household-toggle");
    await app.pickHousehold("B03"); // putting the card down takes the name off the control
    assert.equal(app.visible("household-chosen"), false);
    assert.equal(app.focusedId(), "household-toggle");
  } finally {
    app.stop();
  }
});

test("Escape inside the households closes the list and returns the focus to its control", async () => {
  const app = await startApp();
  try {
    await app.click("household-toggle");
    app.doc.querySelectorAll("#household-list li")[0].querySelector("button").focus();
    key(app, "household-menu", "Escape");
    assert.equal(expanded(app, "household-toggle"), "false");
    assert.equal(app.focusedId(), "household-toggle");
  } finally {
    app.stop();
  }
});

test("opening one dropdown closes the other, so only one panel is open", async () => {
  const app = await startApp();
  try {
    await app.click("household-toggle");
    await app.click("saved-toggle");
    assert.equal(expanded(app, "saved-toggle"), "true");
    assert.equal(expanded(app, "household-toggle"), "false");
    assert.equal(panelOpen(app, "household-panel"), "false");
    await app.click("household-toggle");
    assert.equal(expanded(app, "household-toggle"), "true");
    assert.equal(expanded(app, "saved-toggle"), "false");
  } finally {
    app.stop();
  }
});

test("the household cards and the saved list are in the header, the toast and the capture card are in the page", async () => {
  const app = await startApp();
  try {
    assert.ok(app.byId("topbar").contains(app.byId("household-list")));
    assert.ok(app.byId("topbar").contains(app.byId("saved-list")));
    assert.equal(app.byId("topbar").contains(app.byId("toast")), false);
    assert.equal(app.byId("household-menu").contains(app.byId("toast")), false);
  } finally {
    app.stop();
  }
});

test("the saved button carries the number of saved records, a zero too", async () => {
  const none = await startApp();
  try {
    assert.equal(none.text("saved-count"), "0");
    assert.equal(none.byId("saved-toggle").dataset.count, "0");
    assert.equal(none.byId("saved-toggle").getAttribute("aria-controls"), "saved-panel");
  } finally {
    none.stop();
  }
  const two = await startApp({ routes: { "GET /api/visits": { json: [visit("v2"), visit("v1")] } } });
  try {
    assert.equal(two.text("saved-count"), "2");
    assert.equal(two.byId("saved-toggle").dataset.count, "2");
    assert.equal(two.doc.querySelectorAll('#saved-list [data-testid="saved-item"]').length, 2);
  } finally {
    two.stop();
  }
});

test("the saved dropdown opens on the button and the focus stays on the button", async () => {
  const app = await startApp();
  try {
    await app.click("saved-toggle");
    assert.equal(expanded(app, "saved-toggle"), "true");
    assert.equal(panelOpen(app, "saved-panel"), "true");
    assert.equal(app.focusedId(), "saved-toggle");
    await app.click("saved-toggle");
    assert.equal(expanded(app, "saved-toggle"), "false");
  } finally {
    app.stop();
  }
});

test("Escape closes the saved dropdown and puts the focus back on its button", async () => {
  const app = await startApp();
  try {
    await app.click("saved-toggle");
    app.byId("saved-panel").focus();
    key(app, "saved-menu", "Escape");
    assert.equal(expanded(app, "saved-toggle"), "false");
    assert.equal(app.focusedId(), "saved-toggle");
    key(app, "saved-menu", "Escape"); // nothing is open: the key is not used up
    assert.equal(expanded(app, "saved-toggle"), "false");
  } finally {
    app.stop();
  }
});

test("a click elsewhere, or the focus leaving, closes the saved dropdown; a click inside does not", async () => {
  const app = await startApp();
  try {
    await app.click("saved-toggle");
    app.doc.fire("click", { target: app.byId("saved-panel") });
    assert.equal(expanded(app, "saved-toggle"), "true", "inside the menu");
    app.doc.fire("click", { target: app.byId("typed-input") });
    assert.equal(expanded(app, "saved-toggle"), "false", "outside the menu");
    await app.click("saved-toggle");
    app.doc.fire("focusin", { target: app.byId("theme-toggle") });
    assert.equal(expanded(app, "saved-toggle"), "false", "the focus went on to the next control");
  } finally {
    app.stop();
  }
});

test("a save raises the count on the button and outlines the button once, while the dropdown is shut", async () => {
  let saved = false;
  const app = await startApp({
    routes: {
      "POST /api/extract": EXTRACT,
      "POST /api/visits": () => {
        saved = true;
        return { status: 201, json: { id: "v-new", red: [] } };
      },
      "GET /api/visits": () => ({ json: saved ? [visit("v-new")] : [] }),
    },
  });
  try {
    assert.equal(app.text("saved-count"), "0");
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.click("confirm-button");
    await app.settle();
    assert.equal(app.text("saved-count"), "1");
    assert.equal(expanded(app, "saved-toggle"), "false", "a save does not open the dropdown");
    assert.equal(app.byId("saved-toggle").classList.contains("flash"), true);
    await app.settle(FLASH_MS + 100);
    assert.equal(app.byId("saved-toggle").classList.contains("flash"), false);
  } finally {
    app.stop();
  }
});
