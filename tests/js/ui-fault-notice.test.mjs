// While a notice that tells of a fault is on the screen, the page must not also read as all clear. ui.js
// writes one attribute, data-fault on the body, where it shows and hides the two notices (the banner and
// the card alert); the style sheet turns the ready cue of the status strip neutral by it. Only a notice of
// tone "error" is a fault: a warning, a toast and the offline line are not. The first button of a fault
// notice moves the focus to the typed box. The banner of a failed save repeats the card's alert, and
// typing is no way on from that: its button saves again. The way on of a banner is brought into view.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { typedBoxView } from "../../app/static/modules/typed-box.js";
import { focusTypedBox, setTypedBox, showCardAlert, showError } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = (key) => HINDI[key];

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

// ---- the button of the banner wears the words of the control it leads to ----

const wordsOf = (element) => ({
  hindi: element.querySelector("span").textContent,
  gloss: element.querySelector(".gloss").textContent,
});
const action = () => doc.getElementById("error-action");
const typedLabel = () => doc.querySelector('label[for="typed-input"]');
const FAILED_SAVE = HINDI["save.failed"];
const LOST = HINDI["ws.lost"];

test("the banner's button is the typing button and says what the typed box says", () => {
  showError(LOST);
  assert.equal(action().dataset.next, "type");
  assert.deepEqual(wordsOf(action()), wordsOf(typedLabel()));
  assert.deepEqual(wordsOf(action()), { hindi: HINDI["typed.label"], gloss: HINDI["typed.label_gloss"] });
});

test("with a draft open the box asks for the change, and the button says so too, and follows the box", () => {
  setTypedBox(typedBoxView({ hasDraft: true, busy: false }), t);
  showError(LOST);
  assert.deepEqual(wordsOf(action()), {
    hindi: HINDI["typed.label_change"],
    gloss: HINDI["typed.label_change_gloss"],
  });
  assert.deepEqual(wordsOf(action()), wordsOf(typedLabel()));
  setTypedBox(typedBoxView({ hasDraft: false, busy: false }), t);
  assert.deepEqual(wordsOf(action()), { hindi: HINDI["typed.label"], gloss: HINDI["typed.label_gloss"] });
});

test("the banner of a failed save repeats the card's alert, and its button saves again", () => {
  showCardAlert(FAILED_SAVE, "error");
  showError(FAILED_SAVE);
  assert.equal(action().dataset.next, "save");
  assert.deepEqual(wordsOf(action()), wordsOf(doc.getElementById("confirm-button")));
  assert.deepEqual(wordsOf(action()), { hindi: HINDI["confirm.button"], gloss: "Correct, save" });
});

test("it does not matter which of the two is shown first", () => {
  showError(FAILED_SAVE);
  assert.equal(action().dataset.next, "type", "alone, the banner is got round by typing");
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(action().dataset.next, "save", "the alert in the card makes it the same failure");
  assert.deepEqual(wordsOf(action()), wordsOf(doc.getElementById("confirm-button")));
});

test("another fault in the banner keeps the typing button, even with a failed save in the card", () => {
  showCardAlert(FAILED_SAVE, "error");
  showError(LOST);
  assert.equal(action().dataset.next, "type");
  assert.deepEqual(wordsOf(action()), wordsOf(typedLabel()));
});

test("a refusal in the card is not a failed save: the banner keeps the typing button", () => {
  showCardAlert(HINDI["field.required"], "warn");
  showError(HINDI["field.required"]);
  assert.equal(action().dataset.next, "type");
});

test("when the alert in the card goes, the banner's button goes back to typing", () => {
  showCardAlert(FAILED_SAVE, "error");
  showError(FAILED_SAVE);
  showCardAlert("");
  assert.equal(action().dataset.next, "type");
  assert.deepEqual(wordsOf(action()), wordsOf(typedLabel()));
});

// ---- a fault notice brings its way on into view ----

function spyOnScroll() {
  const asked = [];
  for (const id of ["error-banner", "error-action"])
    doc.getElementById(id).scrollIntoView = (options) => asked.push([id, options]);
  return asked;
}

test("a fault in the banner is brought into view with its button, the least the page has to move", () => {
  const asked = spyOnScroll();
  showError(LOST);
  assert.deepEqual(asked, [
    ["error-banner", { block: "nearest" }],
    ["error-action", { block: "nearest" }],
  ]);
});

test("a warning, an empty banner and the banner of a failed save are not scrolled to", () => {
  const asked = spyOnScroll();
  showError(HINDI["mic.insecure"], "warn");
  showError("");
  assert.deepEqual(asked, [], "a warning and an empty banner stay where they are");
  showCardAlert(FAILED_SAVE, "error");
  showError(FAILED_SAVE);
  assert.deepEqual(asked, [], "she is at the card, and the card's alert is the one brought into view");
});
