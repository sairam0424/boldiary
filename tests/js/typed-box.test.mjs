import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { clearTypedBox, setTypedBox } from "../../app/static/modules/ui.js";
import { typedBoxView } from "../../app/static/modules/typed-box.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);

test("with no draft the box is for the report, and the button makes the record", () => {
  assert.deepEqual(typedBoxView({ hasDraft: false, busy: false }), {
    labelKey: "typed.label",
    labelGlossKey: "typed.label_gloss",
    submitKey: "typed.submit",
    submitGlossKey: "typed.submit_gloss",
    placeholderKey: null,
    disabled: false,
  });
});

test("with a draft the same box says it is for the change, and has a placeholder", () => {
  assert.deepEqual(typedBoxView({ hasDraft: true, busy: false }), {
    labelKey: "typed.label_change",
    labelGlossKey: "typed.label_change_gloss",
    submitKey: "typed.submit_change",
    submitGlossKey: "typed.submit_change_gloss",
    placeholderKey: "typed.placeholder_change_bp",
    disabled: false,
  });
});

test("the button is off while the page is busy, in either mode", () => {
  assert.equal(typedBoxView({ hasDraft: false, busy: true }).disabled, true);
  assert.equal(typedBoxView({ hasDraft: true, busy: true }).disabled, true);
});

test("every text of both modes exists in hi.json, and the idle ones are the ones index.html paints", () => {
  for (const hasDraft of [false, true])
    for (const [name, key] of Object.entries(typedBoxView({ hasDraft, busy: false })))
      if (name.endsWith("Key") && key !== null) {
        assert.ok(Object.hasOwn(DICT, key), key);
        assert.ok(DICT[key].trim().length > 0, key);
      }
  assert.match(INDEX, new RegExp(`data-i18n="typed.label">${DICT["typed.label"]}</span><small class="gloss" lang="en">${DICT["typed.label_gloss"]}<`));
  assert.match(INDEX, new RegExp(`data-i18n="typed.submit">${DICT["typed.submit"]}</span><small class="gloss" lang="en">${DICT["typed.submit_gloss"]}<`));
});

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const shown = () => {
  const label = doc.querySelector('label[for="typed-input"]');
  const submit = doc.getElementById("typed-submit");
  return {
    label: label.querySelector("span").textContent,
    labelGloss: label.querySelector(".gloss").textContent,
    submit: submit.querySelector("span").textContent,
    submitGloss: submit.querySelector(".gloss").textContent,
    placeholder: doc.getElementById("typed-input").placeholder,
    disabled: submit.disabled,
  };
};

test("the page shows the mode of the box: label, gloss, button, placeholder and the off state", () => {
  setTypedBox(typedBoxView({ hasDraft: true, busy: true }), t);
  assert.deepEqual(shown(), {
    label: DICT["typed.label_change"],
    labelGloss: DICT["typed.label_change_gloss"],
    submit: DICT["typed.submit_change"],
    submitGloss: DICT["typed.submit_change_gloss"],
    placeholder: DICT["typed.placeholder_change_bp"],
    disabled: true,
  });
  setTypedBox(typedBoxView({ hasDraft: false, busy: false }), t);
  assert.deepEqual(shown(), {
    label: DICT["typed.label"],
    labelGloss: DICT["typed.label_gloss"],
    submit: DICT["typed.submit"],
    submitGloss: DICT["typed.submit_gloss"],
    placeholder: "",
    disabled: false,
  });
});

test("clearTypedBox empties the box", () => {
  doc.getElementById("typed-input").value = "पुरानी रिपोर्ट";
  clearTypedBox();
  assert.equal(doc.getElementById("typed-input").value, "");
});
