// A failed save is written in the card, and the page scrolls to it unless that would push a red banner out of
// the window (tests/js/ui-card-alert-guard.test.mjs). With a banner up the alert stays below the fold, so the
// failure is also told in the toast, above the pinned bar where Save is, and not over the banner at the top.
// The fake DOM has no geometry: each test gives the alert, the bar and the window the numbers it needs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { showCardAlert, showToast } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const FAILED_SAVE = HINDI["save.failed"];
const WINDOW_HEIGHT = 844;
const BAR_TOP = 690;
const TOAST_ABOVE_THE_BAR = "bar";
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
  el("decision-bar").getBoundingClientRect = () => ({ top: BAR_TOP, bottom: WINDOW_HEIGHT, height: 154 });
}

test("an alert below the fold (a red banner keeps its place) is also told in a toast above the bar", () => {
  layout({ alertTop: 1189 });
  showCardAlert(FAILED_SAVE, "error");
  const toast = el("toast");
  assert.equal(toast.hidden, false);
  assert.equal(toast.textContent, FAILED_SAVE);
  assert.equal(toast.dataset.place, TOAST_ABOVE_THE_BAR);
  assert.equal(el("card-alert").hidden, false, "the alert in the card is up all the same");
});

test("the toast is not a second announcement: the alert is the one a screen reader reads", () => {
  layout({ alertTop: 1189 });
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").getAttribute("aria-hidden"), "true");
});

test("a refusal (a warning) that is out of the window is told the same way", () => {
  layout({ alertTop: 1189 });
  showCardAlert(HINDI["field.required"], "warn");
  assert.equal(el("toast").textContent, HINDI["field.required"]);
  assert.equal(el("toast").dataset.place, TOAST_ABOVE_THE_BAR);
});

test("an alert below the top of the window and above the bar needs no toast", () => {
  layout({ alertTop: 400 });
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").hidden, true);
});

test("an alert that is partly behind the bar is not in the window", () => {
  layout({ alertTop: 640, alertBottom: 730 });
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").hidden, false);
  assert.equal(el("toast").dataset.place, TOAST_ABOVE_THE_BAR);
});

test("an alert above the top of the window is not in the window either", () => {
  layout({ alertTop: -40, alertBottom: 50 });
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").hidden, false);
});

test("a page without geometry (a test double) is left alone", () => {
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").hidden, true);
});

test("the toast above the bar stays longer than a plain one", () => {
  layout({ alertTop: 1189 });
  showToast("a plain toast");
  const plain = timers.at(-1).ms;
  showCardAlert(FAILED_SAVE, "error");
  assert.ok(timers.at(-1).ms > plain, `${timers.at(-1).ms} ms is not longer than ${plain} ms`);
});

test("taking the alert down takes its toast down with it", () => {
  layout({ alertTop: 1189 });
  showCardAlert(FAILED_SAVE, "error");
  showCardAlert("");
  assert.equal(el("toast").hidden, true);
});

test("taking the alert down leaves a plain toast that is up for something else", () => {
  showToast("a plain toast");
  showCardAlert("");
  assert.equal(el("toast").hidden, false);
  assert.equal(el("toast").textContent, "a plain toast");
});

test("a failure that is now in the window takes down the toast an earlier one left", () => {
  layout({ alertTop: 1189 });
  showCardAlert(FAILED_SAVE, "error");
  layout({ alertTop: 400 });
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(el("toast").hidden, true);
});

test("a plain toast is drawn where toasts always were, and is read out", () => {
  layout({ alertTop: 1189 });
  showCardAlert(FAILED_SAVE, "error");
  showToast("a plain toast");
  const toast = el("toast");
  assert.equal(toast.dataset.place, undefined);
  assert.equal(toast.getAttribute("aria-hidden"), null);
  assert.equal(toast.textContent, "a plain toast");
});
