// Below 600 px the sample voice and the mute switch are moved out of the card of the microphone (the switch into the
// title row, the voice into the status strip beside the demo chip) and back from 600 px up. The same two nodes
// move: nothing is made or copied, so their ids and listeners go with them.
import assert from "node:assert/strict";
import { test } from "node:test";
import { PHONE_QUERY, placePhoneTools } from "../../app/static/modules/phone-tools.js";

// A page of plain nodes that know their parent and move like DOM nodes (after, prepend).
function makePage() {
  const nodes = new Map();
  const make = (id) => {
    const node = {
      id,
      parent: null,
      children: [],
      detach() {
        if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
        this.parent = null;
      },
      attach(parent, index) {
        this.detach();
        parent.children.splice(index, 0, this);
        this.parent = parent;
      },
      after(other) {
        other.attach(this.parent, this.parent.children.indexOf(this) + 1);
      },
      prepend(...others) {
        others.forEach((other, index) => other.attach(this, index));
      },
    };
    nodes.set(id, node);
    return node;
  };
  const tools = make("tools");
  const strip = make("status-pills");
  const topbar = make("topbar");
  const title = make("title");
  title.attach(topbar, 0);
  const sample = make("sample-button");
  const mute = make("mute-toggle");
  const correct = make("sample-correct-button");
  [sample, mute, correct].forEach((node, index) => node.attach(tools, index));
  const chip = make("demo-chip");
  const status = make("status");
  [chip, status].forEach((node, index) => node.attach(strip, index));
  const doc = {
    getElementById: (id) => nodes.get(id) ?? null,
    querySelector: (selector) => (selector === "#topbar h1" ? title : null),
  };
  return { doc, tools, strip, topbar, sample, mute, correct, chip, status, title };
}

function makeWindow(matches) {
  const listeners = [];
  const query = {
    matches,
    media: null,
    addEventListener: (type, handler) => type === "change" && listeners.push(handler),
  };
  return {
    query,
    win: { matchMedia: (media) => ((query.media = media), query) },
    change(next) {
      query.matches = next;
      listeners.forEach((handler) => handler({ matches: next }));
    },
  };
}

const ids = (parent) => parent.children.map((node) => node.id);

test("on a phone the switch follows the title and the voice follows the demo chip", () => {
  const page = makePage();
  const { win, query } = makeWindow(true);
  placePhoneTools(page.doc, win);
  assert.equal(query.media, PHONE_QUERY);
  assert.deepEqual(ids(page.topbar), ["title", "mute-toggle"]);
  assert.deepEqual(ids(page.strip), ["demo-chip", "sample-button", "status"]);
  assert.deepEqual(ids(page.tools), ["sample-correct-button"], "the replies of a sample draft stay in the card");
});

test("from 600 px both are back, first in #tools and in their old order", () => {
  const page = makePage();
  const { win } = makeWindow(false);
  placePhoneTools(page.doc, win);
  assert.deepEqual(ids(page.tools), ["sample-button", "mute-toggle", "sample-correct-button"]);
  assert.deepEqual(ids(page.strip), ["demo-chip", "status"]);
  assert.deepEqual(ids(page.topbar), ["title"]);
});

test("a window that is resized across 600 px moves the same two nodes both ways", () => {
  const page = makePage();
  const { win, change } = makeWindow(false);
  placePhoneTools(page.doc, win);
  change(true);
  assert.equal(page.mute.parent, page.topbar);
  assert.equal(page.sample.parent, page.strip);
  change(false);
  assert.deepEqual(ids(page.tools), ["sample-button", "mute-toggle", "sample-correct-button"]);
  assert.equal(page.doc.getElementById("mute-toggle"), page.mute, "no node was made or copied");
});

test("a page without matchMedia, or without one of the parts, is left as it is", () => {
  const page = makePage();
  placePhoneTools(page.doc, {});
  assert.deepEqual(ids(page.tools), ["sample-button", "mute-toggle", "sample-correct-button"]);
  const lonely = makePage();
  lonely.doc.getElementById = (id) => (id === "demo-chip" ? null : { id });
  placePhoneTools(lonely.doc, makeWindow(true).win);
  assert.deepEqual(ids(lonely.tools), ["sample-button", "mute-toggle", "sample-correct-button"]);
  placePhoneTools(null, makeWindow(true).win);
});
