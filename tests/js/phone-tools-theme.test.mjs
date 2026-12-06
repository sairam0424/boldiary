// Below 600 px the mute switch is moved into the title row. With the dark-mode switch there, the mute switch goes
// after it, so the order of the keyboard (theme, then mute) is the order of the eye (left to right). From 600 px
// up the dark-mode switch is not touched.
import assert from "node:assert/strict";
import { test } from "node:test";
import { placePhoneTools } from "../../app/static/modules/phone-tools.js";

function makePage({ withTheme }) {
  const nodes = new Map();
  const make = (id) => {
    const node = {
      id,
      parent: null,
      children: [],
      attach(parent, index) {
        if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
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
  const topbar = make("topbar");
  const title = make("title");
  const theme = withTheme ? make("theme-toggle") : null;
  const banner = make("net-banner");
  [title, theme, banner].filter(Boolean).forEach((node, index) => node.attach(topbar, index));
  const tools = make("tools");
  const [sample, mute] = [make("sample-button"), make("mute-toggle")];
  [sample, mute].forEach((node, index) => node.attach(tools, index));
  const strip = make("status-pills");
  const chip = make("demo-chip");
  chip.attach(strip, 0);
  const doc = {
    getElementById: (id) => nodes.get(id) ?? null,
    querySelector: (selector) => (selector === "#topbar h1" ? title : null),
  };
  return { doc, topbar, tools, theme, mute };
}

function makeWindow(matches) {
  const listeners = [];
  const query = { matches, addEventListener: (type, handler) => type === "change" && listeners.push(handler) };
  return {
    win: { matchMedia: () => query },
    change(next) {
      query.matches = next;
      listeners.forEach((handler) => handler({ matches: next }));
    },
  };
}

const ids = (parent) => parent.children.map((node) => node.id);

test("on a phone the mute switch follows the theme switch, and the banner slot stays last", () => {
  const page = makePage({ withTheme: true });
  placePhoneTools(page.doc, makeWindow(true).win);
  assert.deepEqual(ids(page.topbar), ["title", "theme-toggle", "mute-toggle", "net-banner"]);
});

test("from 600 px the theme switch stays where it is and the mute switch is back in the card", () => {
  const page = makePage({ withTheme: true });
  const { win, change } = makeWindow(true);
  placePhoneTools(page.doc, win);
  change(false);
  assert.deepEqual(ids(page.topbar), ["title", "theme-toggle", "net-banner"]);
  assert.deepEqual(ids(page.tools), ["sample-button", "mute-toggle"]);
  change(true);
  assert.deepEqual(ids(page.topbar), ["title", "theme-toggle", "mute-toggle", "net-banner"]);
  assert.equal(page.doc.getElementById("theme-toggle"), page.theme, "the same node all along");
});

test("a page without the theme switch is placed as before", () => {
  const page = makePage({ withTheme: false });
  placePhoneTools(page.doc, makeWindow(true).win);
  assert.deepEqual(ids(page.topbar), ["title", "mute-toggle", "net-banner"]);
});
