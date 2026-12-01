// A failed save is told once, in the notice that stands in the pinned bar over Save (no toast repeats it, wherever
// the page happens to be scrolled), and the toast keeps two jobs: a hint at the top of the window, and the
// confirmation of a save (tone "ok"), which stays a little longer. The fake DOM has no geometry, so a test that
// needs a place gives the alert and the bar the numbers it needs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { showCardAlert, showToast } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const FAILED_SAVE = HINDI["save.failed"];
const WINDOW_HEIGHT = 844;
const realSetTimeout = globalThis.setTimeout;
const realClearTimeout = globalThis.clearTimeout;

let doc;
let timers;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
  globalThis.innerHeight = WINDOW_HEIGHT;
  timers = [];
  // a toast sets a timer to take itself down; the test keeps it instead of waiting for it
  globalThis.setTimeout = (callback, ms) => timers.push({ callback, ms });
  globalThis.clearTimeout = () => {};
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.innerHeight;
  delete globalThis.scrollY;
  delete globalThis.scrollTo;
  globalThis.setTimeout = realSetTimeout;
  globalThis.clearTimeout = realClearTimeout;
});
const el = (id) => doc.getElementById(id);

// the alert's box and the bar's box, as the window shows them now
function layout({ alertTop, alertBottom = alertTop + 90 }) {
  el("card-alert").getBoundingClientRect = () => ({ top: alertTop, bottom: alertBottom });
  el("decision-bar").getBoundingClientRect = () => ({ top: 690, bottom: WINDOW_HEIGHT, height: 154 });
}

test("the notice of a failed save stands in the pinned bar, before Save and the open-items line", () => {
  const bar = el("decision-bar");
  assert.ok(bar.contains(el("card-alert")), "the alert is not in the bar");
  assert.ok(bar.contains(el("save-retry")), "the button that tries again is not in the bar");
  const ids = bar.children.map((child) => child.id);
  assert.ok(ids.indexOf("card-alert") < ids.indexOf("confirm-button"));
  assert.equal(ids[ids.indexOf("card-alert") + 1], "save-retry", "the button follows its notice");
});

for (const alertTop of [1189, 400, -40]) {
  test(`a failed save is never also a toast (the alert at ${alertTop} px)`, () => {
    layout({ alertTop });
    showCardAlert(FAILED_SAVE, "error");
    assert.equal(el("card-alert").hidden, false);
    assert.equal(el("toast").hidden, true, "the toast says it again");
    assert.equal(el("toast").textContent, "");
  });
}

test("a refusal (a warning) is not a toast either", () => {
  layout({ alertTop: 1189 });
  showCardAlert(HINDI["field.required"], "warn");
  assert.equal(el("toast").hidden, true);
});

test("a page without geometry (a test double) is left alone", () => {
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").hidden, true);
});

test("taking the alert down leaves a plain toast that is up for something else", () => {
  showToast("a plain toast");
  showCardAlert("");
  assert.equal(el("toast").hidden, false);
  assert.equal(el("toast").textContent, "a plain toast");
});

test("a plain toast is a hint at the top: no tone, read out, taken down after four seconds", () => {
  showToast("a plain toast");
  const toast = el("toast");
  assert.equal(toast.dataset.tone, "");
  assert.equal(toast.dataset.place, undefined);
  assert.equal(toast.getAttribute("aria-hidden"), null);
  assert.equal(toast.textContent, "a plain toast");
  assert.equal(timers.at(-1).ms, 4000);
  timers.at(-1).callback();
  assert.equal(toast.hidden, true);
});

test("the confirmation of a save has the tone ok and stays about six seconds", () => {
  showToast("saved", undefined, undefined, "ok");
  const toast = el("toast");
  assert.equal(toast.dataset.tone, "ok");
  assert.equal(toast.getAttribute("aria-hidden"), null, "a screen reader reads it");
  assert.equal(timers.at(-1).ms, 6000);
  timers.at(-1).callback();
  assert.equal(toast.hidden, true, "it goes by itself");
});

test("a plain toast after a confirmation is a plain one again", () => {
  showToast("saved", undefined, undefined, "ok");
  showToast("a plain toast");
  assert.equal(el("toast").dataset.tone, "");
  assert.equal(timers.at(-1).ms, 4000);
});

test("the toast stands in the household list, under its rows, so that a confirmation covers no heading", () => {
  const list = el("household-list");
  assert.ok(list.contains(el("toast")));
  const ids = list.children.map((child) => child.id || child.localName);
  assert.equal(ids.at(-1), "toast", "the toast is the last thing in the list's section");
});
