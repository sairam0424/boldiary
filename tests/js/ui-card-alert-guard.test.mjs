// A failed save is written in the pinned bar, which is taller with it, so the last line of the record is
// brought above the bar. That scroll follows the rule of every other courtesy scroll of the page: a red banner
// that is in the window stays in it. The fake DOM has no geometry, so the test gives the banner a box that
// moves with the page's scroll position.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { showCardAlert } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const FAILED_SAVE = HINDI["save.failed"];

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.scrollY;
  delete globalThis.scrollTo;
});
const el = (id) => doc.getElementById(id);

const START_Y = 80;
const BANNER_TOP = 8;
const BANNER_HEIGHT = 236;
// the page's scroll position, the red banner that moves with it, and a record of every scrollTo
function scrollingPage({ y = START_Y, red = true } = {}) {
  const jumps = [];
  el("status-mirror").textContent = "the last line of the record";
  globalThis.scrollY = y;
  globalThis.scrollTo = (left, to) => {
    jumps.push([left, to]);
    globalThis.scrollY = to;
  };
  const banner = el("danger-banner");
  banner.hidden = !red;
  banner.getBoundingClientRect = () => {
    const now = BANNER_TOP - (globalThis.scrollY - y);
    return { top: now, bottom: now + BANNER_HEIGHT };
  };
  return jumps;
}
// what each element's scrollIntoView does to the page: it moves it down by that many pixels
function moves(byPixels) {
  for (const [id, pixels] of Object.entries(byPixels))
    el(id).scrollIntoView = () => {
      globalThis.scrollY += pixels;
    };
}

test("a failed save whose scroll would push the red banner out of the window leaves the page where it was", () => {
  const jumps = scrollingPage();
  moves({ "status-mirror": 600 });
  showCardAlert(FAILED_SAVE, "error");
  assert.deepEqual(jumps, [[0, START_Y]]);
  assert.equal(globalThis.scrollY, START_Y);
  assert.equal(el("card-alert").hidden, false, "the alert is up all the same");
});

test("a refusal (a warning) is held to the same rule", () => {
  const jumps = scrollingPage();
  moves({ "status-mirror": 600 });
  showCardAlert(HINDI["field.required"], "warn");
  assert.deepEqual(jumps, [[0, START_Y]]);
});

test("a failed save that moves the page a little, with the banner still in the window, is scrolled to", () => {
  const jumps = scrollingPage();
  moves({ "status-mirror": 30 });
  showCardAlert(FAILED_SAVE, "error");
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 30);
});

test("with no red banner on the page the last line is scrolled to as far as it takes", () => {
  const jumps = scrollingPage({ red: false });
  moves({ "status-mirror": 600 });
  showCardAlert(FAILED_SAVE, "error");
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 600);
});

test("an alert that is taken down scrolls nothing", () => {
  const jumps = scrollingPage();
  const asked = [];
  el("status-mirror").scrollIntoView = (options) => asked.push(options);
  showCardAlert("");
  assert.deepEqual(asked, []);
  assert.deepEqual(jumps, []);
});
