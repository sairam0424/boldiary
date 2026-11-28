import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { dangerTexts } from "../../app/static/modules/view-model.js";

const DICT = JSON.parse(readFileSync(new URL("../../app/static/i18n/hi.json", import.meta.url), "utf8"));
const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");

test("a red banner uses the red title, gloss, label and action", () => {
  assert.deepEqual(dangerTexts("red"), {
    title: "danger.title",
    gloss: "danger.gloss",
    label: "danger.label",
    action: "danger.action",
  });
});

test("a check banner has its own text in all four places", () => {
  const check = dangerTexts("check");
  const red = dangerTexts("red");
  for (const place of ["title", "gloss", "label", "action"])
    assert.notEqual(check[place], red[place], place);
});

test("an unknown level is treated as red, the side that cannot under-warn", () => {
  assert.deepEqual(dangerTexts("something"), dangerTexts("red"));
  assert.deepEqual(dangerTexts(undefined), dangerTexts("red"));
});

test("every text key of both levels exists in hi.json", () => {
  for (const level of ["red", "check"])
    for (const key of Object.values(dangerTexts(level))) {
      assert.ok(Object.hasOwn(DICT, key), key);
      assert.ok(DICT[key].trim().length > 0, key);
    }
});

test("a check banner carries no red-level wording: nothing says at once, or emergency", () => {
  const check = dangerTexts("check");
  for (const place of ["title", "gloss", "label", "action"]) {
    assert.doesNotMatch(DICT[check[place]], /तुरंत|at once|immediately|PHC/i, place);
  }
  assert.match(DICT[dangerTexts("red").action], /तुरंत/);
  assert.match(DICT[dangerTexts("red").gloss], /at once/);
});

test("the red texts in the dictionary are the ones index.html paints first", () => {
  const label = /id="danger-banner"[^>]*aria-label="([^"]*)"/.exec(INDEX)[1];
  const gloss = /<small class="gloss" lang="en">(Danger sign![^<]*)<\/small>/.exec(INDEX)[1];
  assert.equal(DICT["danger.label"], label);
  assert.equal(DICT["danger.gloss"], gloss);
});

test("the mute button's English glosses are in the dictionary", () => {
  assert.equal(DICT["mute.mute_gloss"], "Mute the voice");
  assert.equal(DICT["mute.unmute_gloss"], "Unmute the voice");
});
