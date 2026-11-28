import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { setMicButton } from "../../app/static/modules/ui.js";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const APP = read("../../app/static/app.js");
const t = createT(DICT);

// The idle label and gloss exactly as index.html paints them.
const MIC_MARKUP =
  /<button id="mic-button"[^>]*><span data-i18n="mic\.start">([^<]*)<\/span><small class="gloss" lang="en">([^<]*)<\/small>/;
const [, IDLE_LABEL, IDLE_GLOSS] = INDEX.match(MIC_MARKUP);

// A stand-in for the one DOM button the function touches; the code under test is the real ui.js.
function fakeMicButton() {
  const label = { textContent: IDLE_LABEL };
  const gloss = { textContent: IDLE_GLOSS };
  const attributes = {};
  return {
    label,
    gloss,
    attributes,
    setAttribute: (name, value) => {
      attributes[name] = value;
    },
    querySelector: (selector) => ({ span: label, ".gloss": gloss })[selector] ?? null,
  };
}

let button;
beforeEach(() => {
  button = fakeMicButton();
  globalThis.document = {
    getElementById: (id) => (id === "mic-button" ? button : null),
  };
});
afterEach(() => {
  delete globalThis.document;
});

test("while the mic listens, the English gloss changes with the Hindi label", () => {
  setMicButton(true, t);
  assert.equal(button.label.textContent, "रोकिए");
  assert.equal(button.gloss.textContent, "Stop");
  assert.notEqual(button.gloss.textContent, IDLE_GLOSS);
  assert.equal(button.attributes["aria-pressed"], "true");
});

test("when listening ends, the label and the gloss both return to the idle text", () => {
  setMicButton(true, t);
  setMicButton(false, t);
  assert.equal(button.label.textContent, IDLE_LABEL);
  assert.equal(button.gloss.textContent, IDLE_GLOSS);
  assert.equal(button.attributes["aria-pressed"], "false");
});

test("the idle gloss in the dictionary is the one index.html paints first", () => {
  assert.equal(DICT["mic.start"], IDLE_LABEL);
  assert.equal(DICT["mic.start_gloss"], IDLE_GLOSS);
});

test("every mic state has a non-empty label and gloss in the dictionary", () => {
  for (const key of ["mic.start", "mic.start_gloss", "mic.stop", "mic.stop_gloss"]) {
    assert.ok(Object.hasOwn(DICT, key), `${key} is missing from hi.json`);
    assert.ok(DICT[key].trim().length > 0, `${key} is empty`);
  }
});

test("app.js drives the mic button only through ui.setMicButton, for both states", () => {
  assert.match(APP, /ui\.setMicButton\(true, model\.t\)/);
  assert.match(APP, /ui\.setMicButton\(false, model\.t\)/);
  assert.doesNotMatch(APP, /setMicActive/);
});
