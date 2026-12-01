// The danger banner is protected by its head: its title and its chips. A scroll made for something else (a
// notice, a button, a row) is taken back when the page was showing them and would no longer show them, even
// if most of the banner's body would still be in the window. The fake DOM has no geometry, so the test gives
// the banner, its title and its chip the boxes they would have, and moves them with the page's scroll.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { focusRecord, showCardAlert } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));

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

const START_Y = 80;
const BANNER_TOP = 8;
const BANNER_HEIGHT = 236;
const TITLE_AT = 18; // 10 px under the banner's top edge
const CHIP_AT = 110;
const TITLE_HEIGHT = 48;
const CHIP_HEIGHT = 36;

// A red banner with a title and one chip, standing `top` px from the top of the window when the page is at
// `y`, and moving up as the page is scrolled down. Returns a record of every scrollTo.
function bannerPage({
  y = START_Y,
  top = BANNER_TOP,
  red = true,
  titleAt = TITLE_AT,
  chipAt = CHIP_AT,
} = {}) {
  const jumps = [];
  // the failed-save notice stands in the pinned bar; what the page moves for it is the last line of the record
  el("status-mirror").textContent = "the last line of the record";
  globalThis.scrollY = y;
  globalThis.scrollTo = (left, to) => {
    jumps.push([left, to]);
    globalThis.scrollY = to;
  };
  const shift = () => globalThis.scrollY - y;
  const box = (offset, height) => () => {
    const now = top + offset - shift();
    return { top: now, bottom: now + height, left: 0, right: 390 };
  };
  const banner = el("danger-banner");
  banner.hidden = !red;
  banner.getBoundingClientRect = box(0, BANNER_HEIGHT);
  banner.querySelector("strong").getBoundingClientRect = box(titleAt - BANNER_TOP, TITLE_HEIGHT);
  const chip = doc.createElement("li");
  el("danger-chips").append(chip);
  chip.getBoundingClientRect = box(chipAt - BANNER_TOP, CHIP_HEIGHT);
  return jumps;
}
// what each element's scrollIntoView does to the page: it moves it down by that many pixels
function moves(byPixels) {
  for (const [id, pixels] of Object.entries(byPixels))
    el(id).scrollIntoView = () => {
      globalThis.scrollY += pixels;
    };
}

test("a scroll that takes the title out of the window is taken back, though most of the banner stays in", () => {
  const jumps = bannerPage();
  moves({ "status-mirror": 40 }); // title 18 -> -22: out; banner bottom 244 -> 204: still well in
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, [[0, START_Y]]);
  assert.equal(globalThis.scrollY, START_Y);
});

test("a scroll that takes a chip out of the window is taken back, though the title stays in", () => {
  // a wide banner: the chips stand in a column beside the title, the first of them higher than the title
  const jumps = bannerPage({ titleAt: 70, chipAt: 14 });
  moves({ "status-mirror": 30 }); // chip 14 -> -16: out; title 70 -> 40: in; banner bottom 244 -> 214: in
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, [[0, START_Y]]);
  assert.equal(globalThis.scrollY, START_Y);
});

test("a scroll that leaves the title and the chip in the window is kept", () => {
  const jumps = bannerPage();
  moves({ "status-mirror": 8 }); // title 18 -> 10, chip 110 -> 102
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 8);
});

test("a banner whose title is already out of the window is held only by its bottom edge, as before", () => {
  const jumps = bannerPage({ top: -40, titleAt: -22, chipAt: 70 }); // title not shown; the bottom is at 196
  moves({ "status-mirror": 60 }); // bottom 196 -> 136: still in
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 60);
});

test("a banner whose title is out of the window goes the way of its bottom edge when that leaves", () => {
  const jumps = bannerPage({ top: -40, titleAt: -22, chipAt: 70 });
  moves({ "status-mirror": 200 }); // bottom 196 -> -4: out
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, [[0, START_Y]]);
});

test("a banner without boxes for its title and chips is held by its bottom edge, as before", () => {
  const jumps = bannerPage();
  delete el("danger-banner").querySelector("strong").getBoundingClientRect;
  moves({ "status-mirror": 40 });
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, [], "the bottom edge is still in the window");
  assert.equal(globalThis.scrollY, START_Y + 40);
});

test("with no red banner a scroll is taken as far as it goes", () => {
  const jumps = bannerPage({ red: false });
  moves({ "status-mirror": 600 });
  showCardAlert(HINDI["save.failed"], "error");
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 600);
});

// ---- a draft that opens: the banner is scrolled to, and the BP row is scrolled to only as far as it allows ----
// (a BP that was heard and is not in doubt has no data-status "amber" and no source "correction")

function heardBpRow(attributes = {}) {
  const row = doc.createElement("div");
  row.setAttribute("id", "record-bp");
  for (const [name, value] of Object.entries(attributes)) row.setAttribute(name, value);
  const label = doc.createElement("dt");
  const hint = doc.createElement("dd");
  const button = doc.createElement("button");
  button.setAttribute("id", "bp-fix-open");
  row.append(label, hint, button);
  el("record-rows").append(row);
  el("record-card").hidden = false;
  const lowAt = (bottom) => () => ({ top: bottom - 20, bottom, left: 0, right: 320 });
  label.getBoundingClientRect = lowAt(600);
  button.getBoundingClientRect = lowAt(640);
  hint.getBoundingClientRect = lowAt(780);
  return { label, hint, button };
}

test("a heard BP row below the fold is not worth the banner's title: the page stays where the banner is", () => {
  const jumps = bannerPage({ top: BANNER_TOP });
  const { hint, button } = heardBpRow();
  globalThis.innerHeight = 844;
  button.scrollIntoView = () => {
    globalThis.scrollY += 30; // title 18 -> -12: out, though the banner's bottom (244 -> 214) is well in
  };
  hint.scrollIntoView = () => {
    globalThis.scrollY += 30;
  };
  focusRecord();
  assert.equal(globalThis.scrollY, START_Y, "the page went back to where the banner was put");
  assert.ok(jumps.length >= 1 && jumps.every(([, to]) => to === START_Y));
});

test("the button's scroll is kept when only the row's would cost the banner its head", () => {
  const jumps = bannerPage({ top: BANNER_TOP });
  const { hint, button } = heardBpRow();
  globalThis.innerHeight = 844;
  button.scrollIntoView = () => {
    globalThis.scrollY += 6; // title 18 -> 12: still in
  };
  hint.scrollIntoView = () => {
    globalThis.scrollY += 30; // title 12 -> -18: out
  };
  focusRecord();
  assert.equal(globalThis.scrollY, START_Y + 6);
  assert.deepEqual(jumps, [[0, START_Y + 6]]);
});

test("a BP row that can be had above the bar without costing the banner its head is scrolled to", () => {
  const jumps = bannerPage({ top: BANNER_TOP });
  const { hint, button } = heardBpRow();
  globalThis.innerHeight = 844;
  button.scrollIntoView = () => {
    globalThis.scrollY += 4;
  };
  hint.scrollIntoView = () => {
    globalThis.scrollY += 4;
  };
  focusRecord();
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 8);
});

// ---- the BP row that is the open item (missing, in doubt, just corrected): its button has to be had ----

const OPEN_ITEMS = [
  ["a BP in doubt", { "data-status": "amber" }],
  ["a BP that is not recorded", { "data-status": "amber", "data-value": "" }],
  ["a BP just corrected", { "data-status": "ok", "data-source": "correction" }],
];

for (const [name, attributes] of OPEN_ITEMS) {
  test(`${name} keeps the button's and the row's scroll when the banner's head goes: the bottom edge holds it`, () => {
    const jumps = bannerPage({ top: BANNER_TOP });
    const { hint, button } = heardBpRow(attributes);
    globalThis.innerHeight = 568;
    button.scrollIntoView = () => {
      globalThis.scrollY += 30; // title 18 -> -12: out; the banner's bottom 244 -> 214: in
    };
    hint.scrollIntoView = () => {
      globalThis.scrollY += 30;
    };
    focusRecord();
    assert.deepEqual(jumps, []);
    assert.equal(globalThis.scrollY, START_Y + 60);
  });
}

test("a BP that is an open item does not take the banner out of the window either", () => {
  const jumps = bannerPage({ top: BANNER_TOP });
  const { hint, button } = heardBpRow({ "data-status": "amber" });
  globalThis.innerHeight = 568;
  button.scrollIntoView = () => {
    globalThis.scrollY += 30;
  };
  hint.scrollIntoView = () => {
    globalThis.scrollY += 300; // the banner's bottom 214 -> -86: out
  };
  focusRecord();
  assert.deepEqual(jumps, [[0, START_Y + 30]], "the row's scroll is taken back, the button's is kept");
  assert.equal(globalThis.scrollY, START_Y + 30);
});
