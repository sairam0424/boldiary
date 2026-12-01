// While a notice that tells of a fault is on the screen, the page must not also read as all clear. ui.js
// writes one attribute, data-fault on the body, where it shows and hides the two notices (the banner and
// the card alert); the style sheet turns the ready cue of the status strip neutral by it. Only a notice of
// tone "error" is a fault: a warning, a toast and the offline line are not. The first button of a fault
// notice moves the focus to the typed box.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { focusTypedBox, showCardAlert, showError } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const fault = () => doc.body.dataset.fault;

test("a banner of tone error sets the fault attribute and hiding it takes the attribute down", () => {
  showError("आवाज़ इंजन शुरू नहीं हुआ");
  assert.equal(fault(), "true");
  showError("");
  assert.equal(fault(), "false");
});

test("a banner of tone warn is not a fault, and a warn banner replaced by an error one is", () => {
  showError("पेज फिर से खोलिए", "warn");
  assert.equal(fault(), "false");
  showError("इंजन से संपर्क टूट गया", "error");
  assert.equal(fault(), "true");
  showError("पेज फिर से खोलिए", "warn");
  assert.equal(fault(), "false", "a fault replaced by a warning is no longer drawn as a fault");
});

test("the card alert is a fault only in tone error", () => {
  showCardAlert("सहेजा नहीं जा सका", "error");
  assert.equal(fault(), "true");
  showCardAlert("यह जानकारी ज़रूरी है", "warn");
  assert.equal(fault(), "false");
  showCardAlert("सहेजा नहीं जा सका", "error");
  showCardAlert("");
  assert.equal(fault(), "false");
});

test("with both notices up, the attribute stays until the last of them is down", () => {
  showError("सहेजा नहीं जा सका");
  showCardAlert("सहेजा नहीं जा सका", "error");
  assert.equal(fault(), "true");
  showError("");
  assert.equal(fault(), "true", "the card alert is still up");
  showCardAlert("");
  assert.equal(fault(), "false");
});

test("the attribute follows the notices and not the other way round: it is never left behind", () => {
  showCardAlert("सहेजा नहीं जा सका", "error");
  showError("सहेजा नहीं जा सका");
  showCardAlert("");
  assert.equal(fault(), "true", "the banner is still up");
  showError("");
  assert.equal(fault(), "false");
  showError("");
  assert.equal(fault(), "false", "hiding what is hidden changes nothing");
});

test("the typed box takes the focus and is brought to the middle of the window", () => {
  const asked = [];
  doc.getElementById("typed-input").scrollIntoView = (options) => asked.push(options);
  doc.getElementById("typed-submit").focus();
  assert.equal(doc.activeElement.id, "typed-submit");
  focusTypedBox();
  assert.equal(doc.activeElement.id, "typed-input");
  assert.deepEqual(asked, [{ block: "center" }]);
});

test("a page that cannot scroll still moves the focus", () => {
  focusTypedBox();
  assert.equal(doc.activeElement.id, "typed-input");
});
