// A corrected row is seen with the danger banner when both fit, the BP panel brings a banner that was
// scrolled out of the window back, and the BP button is kept clear of the pinned bar when the banner's chips
// change. The fake DOM has no geometry, so each test gives the elements the boxes it needs and a page whose
// scroll position moves them.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { BP_FIX } from "../../app/static/modules/numeric-fix.js";
import { flashRows, focusRecord, openNumericFix, renderDanger } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = (key) => HINDI[key] ?? key;

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.scrollY;
  delete globalThis.scrollTo;
  delete globalThis.innerHeight;
});
const el = (id) => doc.getElementById(id);

// ---- the page: where it is scrolled, and where the banner (and any other box) is because of that ----
const START_Y = 80;
const BANNER_TOP = 8;
const BANNER_HEIGHT = 236;
// the page's scroll position, the red banner that moves with it, and a record of every scrollTo
function scrollingPage({ y = START_Y, red = true, top = BANNER_TOP } = {}) {
  const jumps = [];
  globalThis.scrollY = y;
  globalThis.scrollTo = (left, to) => {
    jumps.push([left, to]);
    globalThis.scrollY = to;
  };
  const banner = el("danger-banner");
  banner.hidden = !red;
  banner.getBoundingClientRect = () => {
    const now = top - (globalThis.scrollY - y);
    return { top: now, bottom: now + BANNER_HEIGHT, left: 0, right: 390 };
  };
  return jumps;
}
// a box that sits `at` pixels from the top of the page when the page is at START_Y
function boxAt(id, at, height = 100, y = START_Y) {
  el(id).getBoundingClientRect = () => {
    const now = at - (globalThis.scrollY - y);
    return { top: now, bottom: now + height, left: 0, right: 390, height };
  };
}
// what each element's scrollIntoView does to the page: it moves it down by that many pixels
function moves(byPixels) {
  for (const [id, pixels] of Object.entries(byPixels))
    el(id).scrollIntoView = () => {
      globalThis.scrollY += pixels;
    };
}
function recordsCalls(id) {
  const calls = [];
  const previous = el(id).scrollIntoView;
  el(id).scrollIntoView = (options) => {
    calls.push(options);
    previous?.(options);
  };
  return calls;
}

// ---- R2-4: a corrected row is seen with the banner when both fit ----

function rowsWith(...keys) {
  for (const key of keys) {
    const row = doc.createElement("div");
    row.setAttribute("id", `record-${key}`);
    el("record-rows").append(row);
  }
  el("record-card").hidden = false;
}

// the pinned bar: as tall as given, at the bottom of a 844 px window whatever the scroll
function barOf(height) {
  globalThis.innerHeight = 844;
  el("decision-bar").getBoundingClientRect = () => ({ top: 844 - height, bottom: 844, height, left: 0, right: 390 });
}

test("a changed row that fits under the banner brings the banner to the top of the window, not the row", () => {
  rowsWith("bp");
  scrollingPage({ top: -60 });
  barOf(154);
  boxAt("record-bp", 270); // 270 px down with the banner at -60: 338 px down once the banner is at the top
  const banner = recordsCalls("danger-banner");
  const row = recordsCalls("record-bp");
  flashRows(["bp"], () => 0);
  assert.deepEqual(banner, [{ block: "start" }]);
  assert.deepEqual(row, []);
});

test("a changed row too far down for the banner and the row to be seen together is scrolled to, as before", () => {
  rowsWith("follow_up_date");
  scrollingPage();
  barOf(154);
  boxAt("record-follow_up_date", 1500);
  const banner = recordsCalls("danger-banner");
  const row = recordsCalls("record-follow_up_date");
  flashRows(["follow_up_date"], () => 0);
  assert.deepEqual(banner, []);
  assert.deepEqual(row, [{ block: "nearest" }]);
});

test("with no red banner a changed row is scrolled to", () => {
  rowsWith("bp");
  scrollingPage({ red: false });
  barOf(154);
  boxAt("record-bp", 270);
  const row = recordsCalls("record-bp");
  flashRows(["bp"], () => 0);
  assert.deepEqual(row, [{ block: "nearest" }]);
});

test("a row that would show less than a few lines of itself beside the banner is scrolled to instead", () => {
  rowsWith("bp");
  scrollingPage();
  barOf(154);
  boxAt("record-bp", 690 - 20); // only 20 px of it would be above the bar
  const banner = recordsCalls("danger-banner");
  const row = recordsCalls("record-bp");
  flashRows(["bp"], () => 0);
  assert.deepEqual(banner, []);
  assert.deepEqual(row, [{ block: "nearest" }]);
});

// ---- R2-4: the BP panel brings a banner that is out of the window back ----

const SPEC_ARGS = { spec: BP_FIX, t, onSend: () => {} };

function panelBox(top, bottom) {
  el("numeric-fix").getBoundingClientRect = () => ({ top, bottom, left: 0, right: 390 });
}

test("the BP panel brings the banner back to the top of the window when it was scrolled out of it", () => {
  scrollingPage({ top: -120 });
  panelBox(500, 844);
  const banner = recordsCalls("danger-banner");
  openNumericFix(SPEC_ARGS);
  assert.deepEqual(banner, [{ block: "start" }]);
});

test("the BP panel brings the banner back when the panel would sit on it", () => {
  scrollingPage({ top: 8 });
  panelBox(170, 568);
  const banner = recordsCalls("danger-banner");
  openNumericFix(SPEC_ARGS);
  assert.deepEqual(banner, [{ block: "start" }]);
});

test("the BP panel leaves the page alone when the banner is in the window and clear of the panel", () => {
  scrollingPage({ top: 8 });
  panelBox(444, 844);
  const banner = recordsCalls("danger-banner");
  openNumericFix(SPEC_ARGS);
  assert.deepEqual(banner, []);
});

test("the BP panel leaves the page alone when there is no banner", () => {
  scrollingPage({ red: false, top: -300 });
  panelBox(100, 500);
  const banner = recordsCalls("danger-banner");
  openNumericFix(SPEC_ARGS);
  assert.deepEqual(banner, []);
});

// ---- the BP button is kept clear of the pinned bar ----

const RED = { code: "ANC_HEADACHE_VISION", level: "red", source_quote: "तेज़ सिरदर्द" };
const CHECK = { code: "ANC_HIGH_BP", level: "check", source_quote: "150 / 100" };

function bpRowWithButton() {
  const row = doc.createElement("div");
  row.setAttribute("id", "record-bp");
  const label = doc.createElement("dt");
  const hint = doc.createElement("dd");
  const button = doc.createElement("button");
  button.setAttribute("id", "bp-fix-open");
  row.append(label, hint, button);
  el("record-rows").append(row);
  el("record-card").hidden = false;
  return { row, label, hint, button };
}

test("when the chips of the banner change the BP button is scrolled to, unless that takes the banner out", () => {
  const { button } = bpRowWithButton();
  const jumps = scrollingPage();
  const asked = recordsCalls("bp-fix-open");
  renderDanger([RED], t);
  assert.deepEqual(asked, [{ block: "nearest" }]);
  renderDanger([RED], t);
  assert.equal(asked.length, 1, "a banner that did not change does not scroll the page");
  moves({ "bp-fix-open": 600 });
  const again = recordsCalls("bp-fix-open");
  renderDanger([RED, CHECK], t);
  assert.deepEqual(again, [{ block: "nearest" }]);
  assert.deepEqual(jumps, [[0, START_Y]], "the scroll that would take the banner out is taken back");
  assert.equal(globalThis.scrollY, START_Y);
  assert.ok(button.parentNode, "the button is the one scrolled to");
});

test("a banner taken down scrolls nothing", () => {
  bpRowWithButton();
  scrollingPage();
  renderDanger([RED], t);
  const asked = recordsCalls("bp-fix-open");
  renderDanger([], t);
  assert.deepEqual(asked, []);
});

test("a draft that opens brings the lowest part of the BP row up above the bar, after its button", () => {
  const { row, label, hint, button } = bpRowWithButton();
  scrollingPage();
  const box = (bottom) => () => ({ top: bottom - 20, bottom, left: 0, right: 320 });
  label.getBoundingClientRect = box(100);
  button.getBoundingClientRect = box(130);
  hint.getBoundingClientRect = box(400);
  const order = [];
  button.scrollIntoView = (options) => order.push(["button", options]);
  hint.scrollIntoView = (options) => order.push(["hint", options]);
  label.scrollIntoView = (options) => order.push(["label", options]);
  row.scrollIntoView = (options) => order.push(["row", options]);
  focusRecord();
  assert.deepEqual(order, [
    ["button", { block: "nearest" }],
    ["hint", { block: "nearest" }],
  ]);
});
