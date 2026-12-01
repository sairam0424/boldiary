// The room a scrolled-to control keeps for the pinned bar is never less than the bar really is: the bar
// writes its height to --bar-live on the root, and again whenever it is resized or hidden.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { trackBarHeight } from "../../app/static/modules/ui.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
  delete globalThis.ResizeObserver;
});
const el = (id) => doc.getElementById(id);

// ---- R2-9: the pinned bar says how tall it really is ----

class FakeObserver {
  static seen = [];
  constructor(callback) {
    this.callback = callback;
    FakeObserver.seen.push(this);
  }
  observe(target) {
    this.target = target;
  }
}

function rootStyle() {
  const written = {};
  doc.documentElement.style = { setProperty: (name, value) => (written[name] = value) };
  return written;
}

test("the bar's real height is written to --bar-live, and again whenever the bar is resized", () => {
  FakeObserver.seen = [];
  globalThis.ResizeObserver = FakeObserver;
  const written = rootStyle();
  el("decision-bar").offsetHeight = 154;
  trackBarHeight();
  assert.equal(written["--bar-live"], "154px");
  assert.equal(FakeObserver.seen.length, 1);
  assert.equal(FakeObserver.seen[0].target, el("decision-bar"));
  el("decision-bar").offsetHeight = 328;
  FakeObserver.seen[0].callback();
  assert.equal(written["--bar-live"], "328px");
  el("decision-bar").offsetHeight = 0; // the card is hidden: no bar, no room to keep
  FakeObserver.seen[0].callback();
  assert.equal(written["--bar-live"], "0px");
});

test("a page without ResizeObserver or without a style on the root is left alone", () => {
  assert.doesNotThrow(() => trackBarHeight());
  rootStyle();
  assert.doesNotThrow(() => trackBarHeight());
});

test("the bar is watched by its border box, so a change of its padding counts as a resize too", () => {
  const asked = [];
  globalThis.ResizeObserver = class {
    observe(target, options) {
      asked.push({ target, options });
    }
  };
  rootStyle();
  el("decision-bar").offsetHeight = 154;
  trackBarHeight();
  assert.deepEqual(asked, [{ target: el("decision-bar"), options: { box: "border-box" } }]);
});
