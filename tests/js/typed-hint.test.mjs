// The hint under the typed box's label: after a send with nothing written it stays on the page (the toast
// goes after a few seconds), the box is marked and described by it, and the cursor is in the box. Any typing
// or the next send takes all of it down. The words are the ones the toast already says (typed.empty).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { clearTypedHint, showTypedHint } from "../../app/static/modules/typed-hint.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const hint = () => doc.getElementById("typed-hint");
const box = () => doc.getElementById("typed-input");

test("the page carries the hint, hidden, in the words of typed.empty, after the label", () => {
  assert.ok(hint(), "the page has #typed-hint");
  assert.equal(hint().hidden, true);
  assert.equal(hint().getAttribute("data-testid"), "typed-hint");
  assert.equal(hint().getAttribute("data-i18n"), "typed.empty");
  assert.equal(hint().textContent, HINDI["typed.empty"]);
  const html = INDEX.slice(INDEX.indexOf('<section id="typed">'));
  assert.ok(html.indexOf('for="typed-input"') < html.indexOf('id="typed-hint"'));
  assert.ok(html.indexOf('id="typed-hint"') < html.indexOf('id="typed-input"'));
});

test("the box asks for Hindi without help from the keyboard's corrections", () => {
  assert.equal(box().getAttribute("lang"), "hi");
  assert.equal(box().getAttribute("spellcheck"), "false");
  assert.equal(box().getAttribute("autocomplete"), "off");
  assert.equal(box().getAttribute("enterkeyhint"), "send");
  assert.equal(box().getAttribute("autofocus"), null);
});

test("showTypedHint shows the hint, marks and describes the box, and puts the cursor in it", () => {
  showTypedHint();
  assert.equal(hint().hidden, false);
  assert.equal(box().getAttribute("aria-invalid"), "true");
  assert.equal(box().getAttribute("aria-describedby"), "typed-hint");
  assert.equal(doc.activeElement, box());
});

test("clearTypedHint takes all of it down", () => {
  showTypedHint();
  clearTypedHint();
  assert.equal(hint().hidden, true);
  assert.equal(box().getAttribute("aria-invalid"), null);
  assert.equal(box().getAttribute("aria-describedby"), null);
});

test("showing twice is the same as showing once, and clearing a hint that is not shown is harmless", () => {
  clearTypedHint();
  showTypedHint();
  showTypedHint();
  assert.equal(box().getAttribute("aria-describedby"), "typed-hint");
  clearTypedHint();
  clearTypedHint();
  assert.equal(hint().hidden, true);
});
