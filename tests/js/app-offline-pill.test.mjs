// The real page: the "works without internet" pill is evidence only while the browser says it is offline.
// It is hidden in the markup, hidden online, shown when navigator.onLine === false, and follows the
// window "online" and "offline" events (the same two the net-banner follows; that notice is slate, drawn with
// the --notice-* tokens, because red is kept for the danger banner).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { HINDI, startApp } from "./support/app-harness.mjs";

const INDEX_HTML = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");

// Runs the listeners the page put on the window, like the browser does when the connection changes.
const fireWindow = (type) => {
  for (const handler of window.listeners.get(type) || []) handler({ type });
};

test("the markup hides the pill from the first paint, so it never flashes before the script runs", () => {
  const tag = /<p id="offline-ok"[^>]*>/.exec(INDEX_HTML);
  assert.ok(tag, "the pill is still a <p id=offline-ok>");
  assert.match(tag[0], /\shidden[\s>]/);
});

test("online, the pill is hidden and the net banner is hidden too", async () => {
  const app = await startApp();
  try {
    assert.equal(navigator.onLine, true);
    assert.equal(app.visible("offline-ok"), false);
    assert.equal(app.byId("offline-ok").hidden, true);
    assert.equal(app.visible("net-banner"), false);
  } finally {
    app.stop();
  }
});

test("offline, the pill is shown with its words, beside the net banner", async () => {
  const app = await startApp();
  try {
    navigator.onLine = false;
    fireWindow("offline");
    assert.equal(app.visible("offline-ok"), true);
    assert.equal(app.byId("offline-ok").hidden, false);
    assert.equal(app.text("offline-ok"), HINDI["status.offline_ok"]);
    assert.equal(app.visible("net-banner"), true);
  } finally {
    app.stop();
  }
});

test("it follows the online and offline events both ways, again and again", async () => {
  const app = await startApp();
  try {
    const seen = [];
    for (const [type, onLine] of [
      ["offline", false],
      ["online", true],
      ["offline", false],
      ["online", true],
    ]) {
      navigator.onLine = onLine;
      fireWindow(type);
      seen.push(app.visible("offline-ok"));
    }
    assert.deepEqual(seen, [true, false, true, false]);
  } finally {
    app.stop();
  }
});

test("a page that opens while already offline shows the pill at boot", async () => {
  const goesOffline = () => {
    navigator.onLine = false;
    return { json: HINDI };
  };
  const app = await startApp({ routes: { "GET /static/i18n/hi.json": goesOffline } });
  try {
    assert.equal(navigator.onLine, false);
    assert.equal(app.visible("offline-ok"), true);
    assert.equal(app.visible("net-banner"), true);
  } finally {
    app.stop();
  }
});

test("only an explicit false counts as offline: an unknown connection state keeps the pill hidden", async () => {
  const app = await startApp();
  try {
    navigator.onLine = undefined;
    fireWindow("online");
    assert.equal(app.visible("offline-ok"), false);
  } finally {
    app.stop();
  }
});
