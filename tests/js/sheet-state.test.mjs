// The BP row's button opens a sheet: a screen reader is told so with aria-expanded, which has to follow the
// sheet (opened, closed by its own button, taken down with the card) and has to be right on a button that is
// drawn again while the sheet stays open.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { setExpanded } from "../../app/static/modules/sheet-state.js";
import * as ui from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";
import { pressKey } from "./support/fake-dom-inputs.mjs";
import { HINDI, recordOf, startApp } from "./support/app-harness.mjs";

const t = createT(HINDI);
const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है";
const fld = (value, extra = {}) => ({ value, source_quote: null, uncertain: false, origin: "speech", ...extra });
const noBp = recordOf({ visit_type: fld("antenatal", { origin: "button" }), bp: fld(null) });
const routes = {
  "POST /api/extract": {
    json: { record: noBp, readback_hi: "लक्ष्मी देवी, बीपी नहीं मिला", red: [], missing: [] },
  },
  "POST /api/tts": { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } },
};
const BP_ROW = {
  key: "bp",
  labelKey: "field.bp",
  valueText: "BP 150/100",
  valueKey: null,
  markerKey: null,
  quote: null,
  sourceKey: null,
  status: "heard",
  dataValue: "150/100",
};

async function withApp(run) {
  const app = await startApp({ routes });
  try {
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await run(app);
  } finally {
    app.stop();
  }
}

const expandedOf = (app) => app.byId("bp-fix-open").getAttribute("aria-expanded");

test("setExpanded writes the word true or false on the BP button, and does nothing without one", () => {
  const doc = new FakeDocument('<div id="record-rows"><button id="bp-fix-open" type="button"></button></div>');
  const button = doc.getElementById("bp-fix-open");
  setExpanded(doc, true);
  assert.equal(button.getAttribute("aria-expanded"), "true");
  setExpanded(doc, false);
  assert.equal(button.getAttribute("aria-expanded"), "false");
  assert.doesNotThrow(() => setExpanded(new FakeDocument("<main></main>"), true));
});

test("the BP button says the sheet is closed when it is made", async () => {
  await withApp((app) => {
    assert.equal(expandedOf(app), "false");
    assert.equal(app.byId("bp-fix-open").getAttribute("aria-controls"), "numeric-fix");
  });
});

test("opening the sheet makes the button say it is open", async () => {
  await withApp(async (app) => {
    await app.click("bp-fix-open");
    assert.equal(app.visible("numeric-fix"), true);
    assert.equal(expandedOf(app), "true");
  });
});

test("closing the sheet with its own button makes the button say it is closed", async () => {
  await withApp(async (app) => {
    await app.click("bp-fix-open");
    await app.click("numfix-close");
    assert.equal(app.visible("numeric-fix"), false);
    assert.equal(expandedOf(app), "false");
  });
});

test("Escape in the sheet and opening it again keep the word in step with the sheet", async () => {
  await withApp(async (app) => {
    await app.click("bp-fix-open");
    pressKey(app.byId("numfix-sys"), "Escape");
    await app.settle();
    assert.equal(expandedOf(app), "false");
    await app.click("bp-fix-open");
    assert.equal(expandedOf(app), "true");
  });
});

test("taking the card down leaves no button that still says the sheet is open", async () => {
  await withApp(async (app) => {
    await app.click("bp-fix-open");
    const held = app.byId("bp-fix-open");
    assert.equal(held.getAttribute("aria-expanded"), "true");
    await app.click("cancel-draft");
    assert.equal(app.visible("numeric-fix"), false);
    assert.equal(held.getAttribute("aria-expanded"), "false");
    assert.equal(app.byId("bp-fix-open"), null);
  });
});

test("a BP button drawn again while the sheet is open says it is open, and one drawn after it closed says closed", async () => {
  await withApp(async (app) => {
    await app.click("bp-fix-open");
    ui.renderRecord({ rows: [BP_ROW], readbackText: "", t });
    assert.equal(expandedOf(app), "true");
    ui.closeNumericFix();
    ui.renderRecord({ rows: [BP_ROW], readbackText: "", t });
    assert.equal(expandedOf(app), "false");
  });
});
