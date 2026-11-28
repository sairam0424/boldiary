import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { renderDanger, setMuteToggle } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);
const flag = (code, level, quote) => ({ code, level, source_quote: quote, sources: ["lexicon"] });

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

function banner() {
  const root = doc.getElementById("danger-banner");
  return {
    root,
    label: root.getAttribute("aria-label"),
    title: root.querySelector("strong").textContent,
    gloss: root.querySelector(".gloss").textContent,
    action: root.querySelector('[data-i18n="danger.action"]').textContent,
    level: root.dataset.level,
    hidden: root.hidden,
  };
}

test("a red banner is named, glossed and told to act at once", () => {
  renderDanger([flag("ANC_BLEEDING", "red", "खून आ रहा है")], t);
  const shown = banner();
  assert.equal(shown.hidden, false);
  assert.equal(shown.level, "red");
  assert.equal(shown.label, DICT["danger.label"]);
  assert.equal(shown.title, DICT["danger.title"]);
  assert.equal(shown.gloss, DICT["danger.gloss"]);
  assert.equal(shown.action, DICT["danger.action"]);
});

test("a check banner says check in the visible words, the gloss, the accessible name and the action", () => {
  renderDanger([flag("ANC_FEVER", "check", "बुखार था")], t);
  const shown = banner();
  assert.equal(shown.level, "check");
  assert.equal(shown.title, DICT["danger.check"]);
  assert.equal(shown.label, DICT["danger.check_label"]);
  assert.equal(shown.gloss, DICT["danger.check_gloss"]);
  assert.equal(shown.action, DICT["danger.check_action"]);
  assert.doesNotMatch(shown.label, /तुरंत/);
  assert.equal(doc.getElementById("danger-chips").children[0].textContent, "बुखार था");
});

test("a banner that moves from check to red, and back, takes the right text each time", () => {
  renderDanger([flag("ANC_FEVER", "check", "बुखार था")], t);
  renderDanger([flag("ANC_FEVER", "check", "बुखार था"), flag("ANC_BLEEDING", "red", "खून आ रहा है")], t);
  const red = banner();
  assert.equal(red.level, "red");
  assert.equal(red.label, DICT["danger.label"]);
  assert.equal(red.gloss, DICT["danger.gloss"]);
  assert.equal(red.action, DICT["danger.action"]);
  renderDanger([flag("ANC_FEVER", "check", "बुखार था")], t);
  assert.equal(banner().action, DICT["danger.check_action"]);
});

test("no flags hides the banner", () => {
  renderDanger([flag("ANC_BLEEDING", "red", "खून आ रहा है")], t);
  renderDanger([], t);
  assert.equal(banner().hidden, true);
});

test("the mute button's gloss comes from the dictionary for both states", () => {
  setMuteToggle(true, t);
  const button = doc.getElementById("mute-toggle");
  assert.equal(button.querySelector(".gloss").textContent, DICT["mute.unmute_gloss"]);
  setMuteToggle(false, t);
  assert.equal(button.querySelector(".gloss").textContent, DICT["mute.mute_gloss"]);
  assert.equal(button.getAttribute("aria-pressed"), "false");
});
