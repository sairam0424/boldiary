// The two page-side strings of tests/helpers/ui_geometry.py that the browser test of the offline pill relies on.
// BELOW_PILLS_JS says whether an element is after the status strip and outside it; PILLS_BOTTOM_JS reads the
// bottom edge of the strip. No browser is needed to pin them: the strings are read from the Python source as
// text and run here against stub nodes, so a slip in them (a wrong operator, a dropped `contains`, the wrong
// direction) turns this file red before a muted batch ever runs the browser test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const SOURCE = readFileSync(new URL("../helpers/ui_geometry.py", import.meta.url), "utf8");

const PRECEDING = 2;
const FOLLOWING = 4;
const CONTAINS = 8;
const CONTAINED_BY = 16;
const StubNode = {
  DOCUMENT_POSITION_PRECEDING: PRECEDING,
  DOCUMENT_POSITION_FOLLOWING: FOLLOWING,
  DOCUMENT_POSITION_CONTAINS: CONTAINS,
  DOCUMENT_POSITION_CONTAINED_BY: CONTAINED_BY,
};
const ESCAPES = { n: "\n", t: "\t", '"': '"', "'": "'", "\\": "\\" };

// The value of the top-level `NAME = ...` of the Python source: every string literal of the statement, joined
// the way Python joins neighbouring literals. Parentheses may wrap it over lines; a comment is skipped.
function pythonString(name) {
  const head = `${name} = `;
  const start = SOURCE.search(new RegExp(`^${name} = `, "m"));
  assert.ok(start >= 0, `${name} is not defined at the top level of ui_geometry.py`);
  let at = start + head.length;
  let depth = 0;
  let out = "";
  while (at < SOURCE.length) {
    const ch = SOURCE[at];
    if (ch === '"' || ch === "'") {
      assert.notEqual(SOURCE.slice(at, at + 3), ch.repeat(3), "a triple-quoted string is not read here");
      at += 1;
      while (SOURCE[at] !== ch) {
        if (SOURCE[at] === "\\") {
          out += ESCAPES[SOURCE[at + 1]] ?? `\\${SOURCE[at + 1]}`;
          at += 2;
        } else {
          out += SOURCE[at];
          at += 1;
        }
      }
      at += 1;
    } else if (ch === "#") {
      while (at < SOURCE.length && SOURCE[at] !== "\n") at += 1;
    } else if (ch === "\n" && depth === 0) {
      break;
    } else {
      if (ch === "(") depth += 1;
      if (ch === ")") depth -= 1;
      at += 1;
    }
  }
  return out;
}

class StubElement {
  constructor(id, bottom = 0) {
    this.id = id;
    this.bottom = bottom;
    this.parent = null;
    this.order = -1;
    this.children = [];
  }

  append(child) {
    child.parent = this;
    this.children.push(child);
    return child;
  }

  contains(other) {
    for (let node = other; node; node = node.parent) if (node === this) return true;
    return false;
  }

  compareDocumentPosition(other) {
    if (other === this) return 0;
    if (this.contains(other)) return FOLLOWING | CONTAINED_BY;
    if (other.contains(this)) return PRECEDING | CONTAINS;
    return other.order > this.order ? FOLLOWING : PRECEDING;
  }

  getBoundingClientRect() {
    return { top: this.bottom - 20, bottom: this.bottom, left: 0, right: 100 };
  }
}

// body > topbar, main > (heading, saved-list), status-zone > (status-pills > (status > label, offline-ok),
// engine-status > row, honesty)
function buildPage(stripBottom = 312.5) {
  const nodes = {};
  const add = (parent, id, bottom) => {
    nodes[id] = new StubElement(id, bottom);
    return parent ? parent.append(nodes[id]) : nodes[id];
  };
  const body = add(null, "body");
  add(body, "topbar");
  const main = add(body, "main");
  add(main, "heading");
  add(main, "saved-list");
  const zone = add(body, "status-zone");
  const strip = add(zone, "status-pills", stripBottom);
  const status = add(strip, "status");
  add(status, "status-label");
  add(strip, "offline-ok");
  const engine = add(zone, "engine-status", 500);
  add(engine, "engine-row");
  add(zone, "honesty", 600);
  let order = 0;
  const number = (node) => {
    node.order = order;
    order += 1;
    for (const child of node.children) number(child);
  };
  number(body);
  const asked = [];
  const document = {
    getElementById(id) {
      asked.push(id);
      return nodes[id] ?? null;
    },
  };
  return { document, nodes, asked };
}

function belowPills(page) {
  const make = new Function("document", "Node", `return ${pythonString("BELOW_PILLS_JS")};`);
  return make(page.document, StubNode);
}

function pillsBottom(page) {
  const make = new Function("document", `return (${pythonString("PILLS_BOTTOM_JS")});`);
  return make(page.document)();
}

test("the strings are read from the Python source and are the page-side code", () => {
  const below = pythonString("BELOW_PILLS_JS");
  const bottom = pythonString("PILLS_BOTTOM_JS");
  assert.match(below, /compareDocumentPosition/);
  assert.match(below, /contains/);
  assert.match(below, /status-pills/);
  assert.match(bottom, /getBoundingClientRect/);
  assert.match(bottom, /status-pills/);
});

test("an element before the strip is not below it", () => {
  const page = buildPage();
  const below = belowPills(page);
  for (const id of ["topbar", "heading", "saved-list"]) {
    assert.equal(below(page.nodes[id]), false, `${id} is before the strip`);
  }
  // the ancestors of the strip start before it too, and they contain it
  for (const id of ["body", "main", "status-zone"]) {
    assert.equal(below(page.nodes[id]), false, `${id} holds or precedes the strip`);
  }
});

test("the strip itself is not below it", () => {
  const page = buildPage();
  assert.equal(belowPills(page)(page.nodes["status-pills"]), false);
});

test("a child or a grandchild of the strip is not below it", () => {
  const page = buildPage();
  const below = belowPills(page);
  for (const id of ["status", "status-label", "offline-ok"]) {
    assert.equal(below(page.nodes[id]), false, `${id} is inside the strip`);
  }
});

test("an element after the strip, and what it holds, is below it", () => {
  const page = buildPage();
  const below = belowPills(page);
  for (const id of ["engine-status", "engine-row", "honesty"]) {
    assert.equal(below(page.nodes[id]), true, `${id} is after the strip`);
  }
});

test("the page-side test is made for the strip with the id status-pills", () => {
  const page = buildPage();
  belowPills(page);
  assert.deepEqual(page.asked, ["status-pills"]);
});

test("PILLS_BOTTOM_JS returns the bottom edge of the strip and of nothing else", () => {
  const online = buildPage(312.5);
  assert.equal(pillsBottom(online), 312.5);
  assert.deepEqual(online.asked, ["status-pills"]);
  const offline = buildPage(356.5);
  assert.equal(pillsBottom(offline), 356.5);
  assert.equal(pillsBottom(offline) - pillsBottom(online), 44);
});
