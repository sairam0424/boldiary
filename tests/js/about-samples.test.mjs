// The sample list of the About sheet (lane R7 tier P1, R7-5b1): one button per sample, built with
// createElement and textContent only. The fake DOM of the app harness has no such nodes, so the module is
// pure and is tried here with stub nodes; the wiring (lane R7-5b2) is not part of this file.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { renderSamples, trimPrefix } from "../../app/static/modules/about-samples.js";
import { STORY_IDS } from "../../app/static/modules/sample-picker.js";

const SOURCE = readFileSync(
  new URL("../../app/static/modules/about-samples.js", import.meta.url),
  "utf8",
);
const SAMPLES = [
  { id: "demo_visit_laxmi", label_hi: "नमूना: लक्ष्मी देवी की एएनसी जाँच", label_en: "Sample: an antenatal visit for Laxmi Devi" },
  { id: "followup_corrected", label_hi: "नमूना: सामान्य बीपी और फॉलो अप", label_en: "Sample: normal blood pressure with a follow-up" },
  { id: "no_fever", label_hi: "नमूना: बुखार नहीं है, ऐसी जाँच", label_en: "Sample: a visit that says there is no fever" },
];

// A stub node: enough of the DOM for the module, and an innerHTML that fails the test when it is touched.
class Node {
  constructor(tag, doc) {
    this.tag = tag;
    this.ownerDocument = doc;
    this.children = [];
    this.attrs = {};
    this.listeners = {};
    this.own = "";
  }
  setAttribute(name, value) {
    this.attrs[name] = String(value);
  }
  appendChild(child) {
    this.children.push(child);
    return child;
  }
  addEventListener(type, handler) {
    (this.listeners[type] ??= []).push(handler);
  }
  click() {
    for (const handler of this.listeners.click ?? []) handler({ type: "click" });
  }
  set textContent(value) {
    this.children = [];
    this.own = String(value);
  }
  get textContent() {
    return this.own + this.children.map((c) => c.textContent).join("");
  }
  set innerHTML(_value) {
    throw new Error("innerHTML must never be used");
  }
}
function rig() {
  const doc = { createElement: (tag) => new Node(tag, doc) };
  return { doc, list: new Node("ul", doc) };
}
const buttonOf = (list, index) => list.children[index].children[0];

test("trimPrefix drops exactly one leading 'नमूना: ' or 'Sample: ' and nothing else", () => {
  assert.equal(trimPrefix("नमूना: लक्ष्मी देवी की एएनसी जाँच"), "लक्ष्मी देवी की एएनसी जाँच");
  assert.equal(trimPrefix("Sample: an antenatal visit"), "an antenatal visit");
  assert.equal(trimPrefix("Sample: Sample: twice"), "Sample: twice", "only the first one goes");
  for (const same of ["नमूना:बिना जगह", "sample: lower case", "A Sample: inside", "नमूना", "Sample:", "", "Example: x"]) {
    assert.equal(trimPrefix(same), same, same);
  }
  for (const odd of [undefined, null, 5, {}]) assert.equal(trimPrefix(odd), odd);
});

test("one li with one button per sample: the ids, the test ids and the two texts", () => {
  const { list } = rig();
  renderSamples(list, SAMPLES, () => {});
  assert.equal(list.children.length, 3);
  SAMPLES.forEach((sample, index) => {
    const item = list.children[index];
    assert.equal(item.tag, "li");
    assert.equal(item.children.length, 1);
    const button = item.children[0];
    assert.equal(button.tag, "button");
    assert.equal(button.attrs.type, "button");
    assert.equal(button.attrs.id, `about-sample-${sample.id}`);
    assert.equal(button.attrs["data-testid"], `about-sample-${sample.id}`);
    assert.deepEqual(button.children.map((c) => c.tag), ["span", "small"]);
    const [hindi, english] = button.children;
    assert.equal(hindi.attrs.lang, "hi");
    assert.equal(english.attrs.lang, "en");
    assert.equal(english.attrs.class, "gloss");
    assert.equal(hindi.textContent, sample.label_hi.replace(/^नमूना: /, ""));
    assert.equal(english.textContent, sample.label_en.replace(/^Sample: /, ""));
  });
  assert.deepEqual(
    list.children.map((item) => buttonOf(list, list.children.indexOf(item)).attrs.id),
    STORY_IDS.map((id) => `about-sample-${id}`),
  );
});

test("a click calls onPick with the id, for story ids only", () => {
  const { list } = rig();
  const picked = [];
  const outsider = { id: "danger_bp", label_hi: "नमूना: ऊँचा बीपी", label_en: "Sample: high blood pressure" };
  renderSamples(list, [...SAMPLES, outsider], (id) => picked.push(id));
  for (let i = 0; i < 4; i += 1) buttonOf(list, i).click();
  assert.deepEqual(picked, STORY_IDS.slice(), "the fourth, which is no story, is not passed on");
  assert.equal(buttonOf(list, 0).listeners.click.length, 1, "one handler per button");
});

test("a click without a handler does nothing and does not throw", () => {
  const { list } = rig();
  renderSamples(list, SAMPLES, undefined);
  assert.doesNotThrow(() => buttonOf(list, 0).click());
});

test("a second render replaces the first and an empty one clears the list", () => {
  const { list } = rig();
  renderSamples(list, SAMPLES, () => {});
  renderSamples(list, SAMPLES.slice(1), () => {});
  assert.deepEqual(
    list.children.map((_, i) => buttonOf(list, i).attrs.id),
    ["about-sample-followup_corrected", "about-sample-no_fever"],
  );
  renderSamples(list, [], () => {});
  assert.equal(list.children.length, 0);
});

test("a label is text, never markup: tags in it stay in a text node", () => {
  const { list } = rig();
  const sample = { id: "no_fever", label_hi: "<b>बोल्ड</b>", label_en: "Sample: <img src=x onerror=alert(1)>" };
  renderSamples(list, [sample], () => {});
  const [hindi, english] = buttonOf(list, 0).children;
  assert.equal(hindi.textContent, "<b>बोल्ड</b>");
  assert.equal(english.textContent, "<img src=x onerror=alert(1)>");
  assert.deepEqual([hindi.children.length, english.children.length], [0, 0]);
});

test("the source keeps to the rules: no HTML text sink, one import, at most 60 lines", () => {
  for (const sink of ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "createContextualFragment", "eval("]) {
    assert.ok(!SOURCE.includes(sink), `${sink} is a sink`);
  }
  const imports = SOURCE.match(/^import .*$/gm) ?? [];
  assert.equal(imports.length, 1);
  assert.match(imports[0], /from "\.\/sample-picker\.js";$/);
  const lines = SOURCE.split("\n").length - 1;
  assert.ok(lines <= 60, `${lines} lines`);
  assert.ok(SOURCE.includes("textContent"), "texts are set with textContent");
});
