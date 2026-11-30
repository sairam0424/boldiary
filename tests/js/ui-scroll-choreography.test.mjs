// Where the page scrolls on purpose: to the banner when a draft appears, to the first changed row after a
// patch, and to the households after a save. The fake DOM has no scrollIntoView, so every call must be
// optional, and the focus must still land on the record heading.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import * as ui from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";
import { RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const CSS = readFileSync(new URL("../../app/static/styles.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = (signs) => ({
  json: {
    record: recordOf({ danger_signs: signs }),
    readback_hi: "बीपी एक सौ पचास बटा सौ",
    red: signs.length > 0 ? ["ANC_HIGH_BP"] : [],
    missing: [],
  },
});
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
const SAVED = { status: 201, json: { id: 1, red: [] } };
const routes = (signs = [RED_SIGN]) => ({
  "POST /api/extract": EXTRACT(signs),
  "POST /api/tts": CLIP,
  "POST /api/visits": SAVED,
  "POST /api/reply": PATCH,
});

// Records every scrollIntoView and focus call an element gets.
function spy(element) {
  const calls = { scroll: [], focus: [] };
  element.scrollIntoView = (options) => calls.scroll.push(options);
  const focus = element.focus.bind(element);
  element.focus = (options) => {
    calls.focus.push(options);
    focus(options);
  };
  return calls;
}

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});
const el = (id) => doc.getElementById(id);

test("focusRecord takes the focus without scrolling and scrolls the banner to the top of the window", () => {
  el("danger-banner").hidden = false;
  el("record-card").hidden = false;
  const heading = spy(el("record-heading"));
  const banner = spy(el("danger-banner"));
  const card = spy(el("record-card"));
  ui.focusRecord();
  assert.equal(doc.activeElement.id, "record-heading");
  assert.deepEqual(heading.focus, [{ preventScroll: true }]);
  assert.deepEqual(banner.scroll, [{ block: "start" }]);
  assert.deepEqual(card.scroll, []);
});

test("with no danger banner the card is what is scrolled to", () => {
  el("record-card").hidden = false;
  const banner = spy(el("danger-banner"));
  const card = spy(el("record-card"));
  ui.focusRecord();
  assert.equal(doc.activeElement.id, "record-heading");
  assert.deepEqual(card.scroll, [{ block: "start" }]);
  assert.deepEqual(banner.scroll, []);
});

test("a page that cannot scroll an element into view is not an error", () => {
  el("record-card").hidden = false;
  assert.equal(el("record-card").scrollIntoView, undefined);
  assert.doesNotThrow(() => ui.focusRecord());
  assert.doesNotThrow(() => ui.flashRows(["bp"], () => 0));
  assert.doesNotThrow(() => ui.revealHouseholds());
  assert.equal(doc.activeElement.id, "record-heading");
});

function rowsIn(card) {
  const rows = el("record-rows");
  for (const key of ["bp", "follow_up_date", "weight_kg"]) {
    const row = doc.createElement("div");
    row.setAttribute("id", `record-${key}`);
    rows.append(row);
  }
  card.hidden = false;
}

test("flashRows outlines every changed row and scrolls the first one into view, nearest edge", () => {
  rowsIn(el("record-card"));
  const first = spy(el("record-follow_up_date"));
  const second = spy(el("record-weight_kg"));
  const timers = [];
  ui.flashRows(["follow_up_date", "weight_kg"], (fn) => timers.push(fn));
  assert.deepEqual(first.scroll, [{ block: "nearest" }]);
  assert.deepEqual(second.scroll, []);
  assert.ok(el("record-follow_up_date").classList.contains("flash"));
  assert.ok(el("record-weight_kg").classList.contains("flash"));
  assert.equal(timers.length, 2, "the outline is still taken down again");
});

test("a changed field with no row on the page is skipped, and no changed row scrolls nothing", () => {
  rowsIn(el("record-card"));
  const known = spy(el("record-bp"));
  ui.flashRows(["not_a_row", "bp"], () => 0);
  assert.deepEqual(known.scroll, [{ block: "nearest" }], "the first row that exists is the one scrolled to");
  const other = spy(el("record-weight_kg"));
  ui.flashRows([], () => 0);
  ui.flashRows(["not_a_row"], () => 0);
  assert.deepEqual(other.scroll, []);
});

test("revealHouseholds scrolls the list of households to the top of the window", () => {
  const list = spy(el("household-list"));
  ui.revealHouseholds();
  assert.deepEqual(list.scroll, [{ block: "start" }]);
});

test("a typed report scrolls to the banner and leaves the focus on the record heading", async () => {
  const app = await startApp({ routes: routes(), secure: true });
  try {
    const banner = spy(app.byId("danger-banner"));
    const heading = spy(app.byId("record-heading"));
    await typedReport(app);
    assert.equal(app.focusedId(), "record-heading");
    assert.ok(heading.focus.some((options) => options && options.preventScroll === true));
    assert.deepEqual(banner.scroll, [{ block: "start" }]);
  } finally {
    app.stop();
  }
});

test("a typed report without a danger sign scrolls to the card", async () => {
  const app = await startApp({ routes: routes([]), secure: true });
  try {
    const card = spy(app.byId("record-card"));
    await typedReport(app);
    assert.equal(app.visible("danger-banner"), false);
    assert.equal(app.focusedId(), "record-heading");
    assert.deepEqual(card.scroll, [{ block: "start" }]);
  } finally {
    app.stop();
  }
});

test("a typed change brings the changed row into view", async () => {
  const app = await startApp({ routes: routes(), secure: true });
  try {
    await typedReport(app);
    app.type("typed-input", "नहीं, फ़ॉलो-अप परसों");
    const changes = [];
    // the row is drawn again by the patch, so the spy goes on the element the page makes for it
    const drawn = app.byId("record-rows");
    const replace = drawn.replaceChildren.bind(drawn);
    drawn.replaceChildren = (...rows) => {
      replace(...rows);
      for (const row of rows)
        if (row.id === "record-follow_up_date") row.scrollIntoView = (options) => changes.push(options);
    };
    await app.click("typed-submit");
    assert.deepEqual(changes, [{ block: "nearest" }]);
  } finally {
    app.stop();
  }
});

test("after a save the next households are scrolled into view", async () => {
  const app = await startApp({ routes: routes(), secure: true });
  try {
    await typedReport(app);
    const list = spy(app.byId("household-list"));
    await app.click("confirm-button");
    assert.equal(app.state(), "saved");
    assert.deepEqual(list.scroll, [{ block: "start" }]);
    assert.equal(app.focusedId(), "mic-button", "the focus plan is unchanged");
  } finally {
    app.stop();
  }
});

test("a cancelled draft does not scroll to the households", async () => {
  const app = await startApp({ routes: routes(), secure: true });
  try {
    await typedReport(app);
    const list = spy(app.byId("household-list"));
    await app.click("cancel-draft");
    assert.equal(app.state(), "idle");
    assert.deepEqual(list.scroll, []);
  } finally {
    app.stop();
  }
});

// The declarations of every plain rule whose selector list holds `selector`.
function declared(selector) {
  const found = {};
  for (const [, selectors, body] of CSS.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (!selectors.split(",").some((part) => part.trim() === selector)) continue;
    for (const declaration of body.split(";")) {
      const [name, ...value] = declaration.split(":");
      if (value.length > 0) found[name.trim()] = value.join(":").trim();
    }
  }
  return found;
}

test("the places the page scrolls to keep a little room above them", () => {
  for (const selector of ["#danger-banner", "#record-card", "#household-list", "#record-rows > div"])
    assert.ok(declared(selector)["scroll-margin-top"], `${selector} has no scroll-margin-top`);
});

test("the danger banner is not moved or restyled to make room for scrolling", () => {
  const banner = declared("#danger-banner");
  for (const name of ["position", "order", "display", "font-size", "opacity", "z-index"])
    assert.equal(banner[name], undefined, `${name} was set on the banner`);
  assert.equal(banner.color, "var(--danger)");
  assert.equal(banner.background, "var(--danger-bg)");
});
