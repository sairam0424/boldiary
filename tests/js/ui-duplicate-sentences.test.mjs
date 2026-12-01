// The page never prints the same sentence, or two of the same meaning, next to itself in a fault state: the
// caption under the microphone repeats the status line, except while a fault notice stands right under it (it
// says why, so the caption says nothing, and comes back with the status line when the notice goes). A notice
// that only warns, or that is not the fault of the moment, leaves the caption as it is unless it says the same. The typed box keeps a name of its
// own (aria-label) for the time its visible label is not drawn, because the button above it says the same.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { typedBoxView } from "../../app/static/modules/typed-box.js";
import { setStatusMirror, setTypedBox, showError } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = (key) => HINDI[key];
const LOST = HINDI["ws.lost"];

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
const caption = () => doc.getElementById("mic-caption").textContent;

test("the caption repeats the status line when no fault notice stands under it", () => {
  setStatusMirror(LOST);
  assert.equal(caption(), LOST);
  showError(HINDI["mic.insecure"], "warn");
  assert.equal(caption(), LOST, "a warning that says something else is no repeat");
  showError(HINDI["mic.insecure"], "warn");
  setStatusMirror(HINDI["mic.insecure"]);
  assert.equal(caption(), "", "a warning that says the same words is one");
});

test("a fault notice with other words silences the caption too: the notice says why, once", () => {
  setStatusMirror(HINDI["mic.blocked"]);
  showError(HINDI["mic.denied"]);
  assert.equal(caption(), "");
  showError("");
  assert.equal(caption(), HINDI["mic.blocked"]);
});

test("the caption says nothing while a notice says the same words, in either order", () => {
  showError(LOST);
  setStatusMirror(LOST);
  assert.equal(caption(), "");
  showError("");
  assert.equal(caption(), LOST, "it comes back when the notice goes");
  setStatusMirror(LOST);
  showError(LOST);
  assert.equal(caption(), "");
});

test("the card's mirror keeps the sentence: only the caption under the microphone steps aside", () => {
  showError(LOST);
  setStatusMirror(LOST);
  assert.equal(doc.getElementById("status-mirror").textContent, LOST);
});

test("a page without a caption is not an error", () => {
  const capture = doc.getElementById("capture");
  const [first, ...rest] = capture.children.filter((child) => child.id !== "mic-caption");
  capture.replaceChildren(first, ...rest);
  assert.equal(doc.getElementById("mic-caption"), null);
  assert.doesNotThrow(() => {
    setStatusMirror(LOST);
    showError(LOST);
  });
});

test("the typed box keeps its name while the label is hidden: the label's Hindi words, with a draft or without", () => {
  setTypedBox(typedBoxView({ hasDraft: false, busy: false }), t);
  assert.equal(doc.getElementById("typed-input").getAttribute("aria-label"), HINDI["typed.label"]);
  setTypedBox(typedBoxView({ hasDraft: true, busy: false }), t);
  assert.equal(doc.getElementById("typed-input").getAttribute("aria-label"), HINDI["typed.label_change"]);
});
