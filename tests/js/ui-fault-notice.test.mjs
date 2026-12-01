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
import { focusRecord, focusTypedBox, setTypedBox, showCardAlert, showError } from "../../app/static/modules/ui.js";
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
  delete globalThis.scrollY;
  delete globalThis.scrollTo;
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

test("a banner that repeats the card's alert (the page does not write one now) still has a button that saves again", () => {
  showCardAlert(FAILED_SAVE, "error");
  showError(FAILED_SAVE);
  assert.equal(action().dataset.next, "save");
  assert.deepEqual(wordsOf(action()), wordsOf(doc.getElementById("save-retry")));
  assert.deepEqual(wordsOf(action()), { hindi: "फिर से सेव कीजिए", gloss: "Save again" });
});

test("the button that tries again has words of its own, so that Save and it never say the same thing twice", () => {
  const save = doc.getElementById("confirm-button");
  const retry = doc.getElementById("save-retry");
  assert.deepEqual(wordsOf(save), { hindi: HINDI["confirm.button"], gloss: "Correct, save" });
  assert.deepEqual(wordsOf(retry), { hindi: "फिर से सेव कीजिए", gloss: "Save again" });
  showCardAlert(FAILED_SAVE, "error");
  assert.notDeepEqual(wordsOf(retry), wordsOf(save));
  assert.deepEqual(wordsOf(retry), { hindi: "फिर से सेव कीजिए", gloss: "Save again" }, "showing it changes no words");
});

test("it does not matter which of the two is shown first", () => {
  showError(FAILED_SAVE);
  assert.equal(action().dataset.next, "type", "alone, the banner is got round by typing");
  showCardAlert(FAILED_SAVE, "error");
  assert.equal(action().dataset.next, "save", "the alert in the card makes it the same failure");
  assert.deepEqual(wordsOf(action()), wordsOf(doc.getElementById("save-retry")));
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
  assert.deepEqual(asked, [], "she is at the card, and the notice in the bar is the one she sees");
});

// ---- a fault never takes the danger banner out of the window ----
// A red flag she can no longer see is worse than a fault she has to scroll to. A notice is brought into view
// only as far as the danger banner, while it is in the window, stays in it (the rule of the BP button too).

const START_Y = 80;
const BANNER_TOP = 8;
const BANNER_HEIGHT = 184;
// the page's scroll position, the danger banner that moves with it, and a record of every scrollTo
function scrollingPage({ y = START_Y, red = true } = {}) {
  const jumps = [];
  globalThis.scrollY = y;
  globalThis.scrollTo = (left, top) => {
    jumps.push([left, top]);
    globalThis.scrollY = top;
  };
  const banner = doc.getElementById("danger-banner");
  banner.hidden = !red;
  banner.getBoundingClientRect = () => {
    const top = BANNER_TOP - (globalThis.scrollY - START_Y);
    return { top, bottom: top + BANNER_HEIGHT };
  };
  return jumps;
}
// what each element's scrollIntoView does to the page: it moves it down by that many pixels
function moves(byPixels) {
  for (const [id, pixels] of Object.entries(byPixels))
    doc.getElementById(id).scrollIntoView = () => {
      globalThis.scrollY += pixels;
    };
}

test("a fault that would push the danger banner out of the window leaves the page where it was", () => {
  const jumps = scrollingPage();
  moves({ "error-banner": 300, "error-action": 60 });
  showError(LOST);
  assert.deepEqual(jumps, [[0, START_Y]]);
  assert.equal(globalThis.scrollY, START_Y);
  assert.equal(fault(), "true", "the notice is up all the same");
});

test("a fault that moves the page a little, with the danger banner still in the window, is scrolled to", () => {
  const jumps = scrollingPage();
  moves({ "error-banner": 20, "error-action": 20 });
  showError(LOST);
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 40);
});

test("with no danger banner on the page the fault is scrolled to as far as it takes", () => {
  const jumps = scrollingPage({ red: false });
  moves({ "error-banner": 300, "error-action": 60 });
  showError(LOST);
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, START_Y + 360);
});

test("a danger banner she has already scrolled away from is not a reason to keep the fault out of sight", () => {
  const jumps = scrollingPage({ y: 700 });
  moves({ "error-banner": 100, "error-action": 20 });
  showError(LOST);
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, 820);
});

test("the last line of the record is not scrolled to, above the taller bar, if that would push the danger banner out", () => {
  const jumps = scrollingPage();
  doc.getElementById("status-mirror").textContent = "the last line of the record";
  moves({ "status-mirror": 400 });
  showCardAlert(FAILED_SAVE, "error");
  assert.deepEqual(jumps, [[0, START_Y]]);
  assert.equal(globalThis.scrollY, START_Y);
});

test("the last line of the record is scrolled to when the danger banner is already out of the window", () => {
  const jumps = scrollingPage({ y: 700 });
  doc.getElementById("status-mirror").textContent = "the last line of the record";
  moves({ "status-mirror": 60 });
  showCardAlert(FAILED_SAVE, "error");
  assert.deepEqual(jumps, []);
  assert.equal(globalThis.scrollY, 760);
});

test("the BP button keeps its rule: it is scrolled to unless that takes the danger banner out", () => {
  const opener = doc.createElement("button");
  opener.setAttribute("id", "bp-fix-open");
  doc.getElementById("record-card").append(opener);
  doc.getElementById("record-card").hidden = false;
  const jumps = scrollingPage();
  moves({ "bp-fix-open": 400, "danger-banner": 0 });
  focusRecord();
  assert.deepEqual(jumps, [[0, START_Y]]);
  assert.equal(globalThis.scrollY, START_Y);
});
