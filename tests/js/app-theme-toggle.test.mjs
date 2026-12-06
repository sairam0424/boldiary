// The real page: the dark-mode switch is in the top bar from the first moment, starts light, flips the theme on
// <html> and says pressed while dark is on. Its name is fixed ("Dark mode"); the state is carried by aria-pressed.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, startApp } from "./support/app-harness.mjs";

test("the switch is a button in the top bar, named by its words, and starts light", async () => {
  const app = await startApp();
  try {
    const toggle = app.byId("theme-toggle");
    assert.equal(toggle.localName, "button");
    assert.equal(toggle.parentNode.id, "topbar");
    assert.equal(toggle.getAttribute("type"), "button");
    assert.equal(toggle.querySelector("span").textContent, HINDI["theme.toggle"]);
    assert.equal(toggle.querySelector(".gloss").textContent, "Dark mode");
    assert.equal(toggle.getAttribute("aria-pressed"), "false");
    assert.notEqual(app.doc.documentElement.getAttribute("data-theme"), "dark");
  } finally {
    app.stop();
  }
});

test("pressing it turns dark on and off, and the name never changes", async () => {
  const app = await startApp();
  try {
    const toggle = app.byId("theme-toggle");
    const name = toggle.textContent;
    await app.click("theme-toggle");
    assert.equal(app.doc.documentElement.getAttribute("data-theme"), "dark");
    assert.equal(toggle.getAttribute("aria-pressed"), "true");
    assert.equal(toggle.textContent, name);
    await app.click("theme-toggle");
    assert.equal(app.doc.documentElement.getAttribute("data-theme"), "light");
    assert.equal(toggle.getAttribute("aria-pressed"), "false");
    assert.equal(toggle.textContent, name);
  } finally {
    app.stop();
  }
});

test("switching the theme changes nothing else on the page", async () => {
  const app = await startApp();
  try {
    const before = [app.state(), app.status(), app.visible("mic-button"), app.visible("record-card")];
    await app.click("theme-toggle");
    assert.deepEqual([app.state(), app.status(), app.visible("mic-button"), app.visible("record-card")], before);
  } finally {
    app.stop();
  }
});
