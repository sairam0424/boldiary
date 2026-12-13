// Hindi text that holds English words (ANM, PHC, BP 150/100, localhost:3000) is read by a screen reader in
// the Hindi voice unless each English run is marked lang="en". langRuns() splits a text into plain strings and
// <span lang="en"> nodes; the text itself, read back, is the text that was given.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { langRuns } from "../../app/static/modules/lang-runs.js";
import { BP_FIX } from "../../app/static/modules/numeric-fix.js";
import { openNumericFix, renderDanger, showError } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const HINDI = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const t = (key) => HINDI[key] ?? key;
const RED = { code: "ANC_HEADACHE_VISION", level: "red", source_quote: "तेज़ सिरदर्द" };
const CHECK = { code: "ANC_HIGH_BP", level: "check", source_quote: "150 / 100" };

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

// A run that is marked shows as <en:text>, a plain one as the string it is.
const shape = (nodes) =>
  nodes.map((node) => (typeof node === "string" ? node : `<${node.getAttribute("lang")}:${node.textContent}>`));
const textOf = (nodes) => nodes.map((node) => (typeof node === "string" ? node : node.textContent)).join("");
const marked = (element) => element.children.filter((child) => child.getAttribute("lang") === "en");

test("a text with no Latin letter is one plain string", () => {
  assert.deepEqual(langRuns("नकारा: सिरदर्द"), ["नकारा: सिरदर्द"]);
  assert.deepEqual(langRuns("5 दिन बाद"), ["5 दिन बाद"], "a number beside Hindi is not English");
});

test("each English word is a run of its own, and the Hindi between them stays plain text", () => {
  assert.deepEqual(shape(langRuns(HINDI["danger.action"])), ["<en:ANM>", " या ", "<en:PHC>", " को तुरंत बताइए"]);
  assert.deepEqual(shape(langRuns(HINDI["danger.check_action"])), ["<en:ANM>", " से एक बार पूछ लीजिए"]);
});

test("words and numbers that belong together are one run: BP 150/100, localhost:3000", () => {
  assert.deepEqual(shape(langRuns("जैसे: BP 150/100 या नहीं")), ["जैसे: ", "<en:BP 150/100>", " या नहीं"]);
  assert.deepEqual(shape(langRuns(HINDI["mic.insecure"])), [
    "इस पते पर माइक नहीं चलता। ऐप को ",
    "<en:localhost:3000>",
    " पर खोलिए",
  ]);
});

test("a run is a span element carrying lang en and its words as text, never as markup", () => {
  const [run] = langRuns("<b>ANM</b>").filter((node) => typeof node !== "string");
  assert.equal(run.localName, "span");
  assert.equal(run.getAttribute("lang"), "en");
  assert.equal(run.textContent, "b");
  assert.deepEqual(shape(langRuns("<b>ANM</b>")), ["<", "<en:b>", ">", "<en:ANM>", "</", "<en:b>", ">"]);
});

test("an empty or missing text gives no node", () => {
  assert.deepEqual(langRuns(""), []);
  assert.deepEqual(langRuns(null), []);
  assert.deepEqual(langRuns(undefined), []);
});

test("read back, the nodes are always the text that was given", () => {
  const texts = Object.values(HINDI).filter((value) => typeof value === "string");
  assert.ok(texts.length > 100);
  for (const text of texts) assert.equal(textOf(langRuns(text)), text);
});

// ---- where the page uses it ----

test("the banner's action line marks ANM and PHC as English, for a red banner and for a check banner", () => {
  renderDanger([RED], t);
  const action = doc.getElementById("danger-action");
  assert.equal(action.textContent, HINDI["danger.action"]);
  assert.deepEqual(
    marked(action).map((run) => run.textContent),
    ["ANM", "PHC"],
  );
  renderDanger([], t);
  renderDanger([CHECK], t);
  assert.equal(action.textContent, HINDI["danger.check_action"]);
  assert.deepEqual(
    marked(action).map((run) => run.textContent),
    ["ANM"],
  );
});

test("the banner keeps one action line and its id when it is written again", () => {
  renderDanger([RED], t);
  renderDanger([], t);
  renderDanger([RED], t);
  assert.equal(doc.querySelectorAll('[data-i18n="danger.action"]').length, 1);
  assert.equal(doc.querySelector('[data-i18n="danger.action"]').id, "danger-action");
});

test("the BP preview in the panel is English as a whole", () => {
  openNumericFix({ spec: BP_FIX, t, onSend: () => {} });
  const preview = doc.getElementById("numfix-preview");
  assert.equal(preview.localName, "output");
  assert.equal(preview.getAttribute("lang"), "en");
  assert.match(preview.textContent, /^BP /);
});

test("a fault notice marks the address it names as English, and an empty notice leaves nothing behind", () => {
  showError(HINDI["mic.insecure"], "warn");
  const banner = doc.getElementById("error-banner");
  assert.equal(banner.textContent, HINDI["mic.insecure"]);
  assert.deepEqual(
    marked(banner).map((run) => run.textContent),
    ["localhost:3000"],
  );
  showError("");
  assert.equal(banner.textContent, "");
  assert.equal(banner.childNodes.length, 0);
  assert.equal(banner.hidden, true);
  showError(HINDI["save.failed"]);
  assert.equal(banner.textContent, HINDI["save.failed"]);
  assert.equal(banner.hidden, false);
});
