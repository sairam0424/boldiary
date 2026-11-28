import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createT, format, loadDict } from "../../app/static/modules/i18n.js";
import { fakeFetch } from "./support/fakes.mjs";

const DICT_URL = new URL("../../app/static/i18n/hi.json", import.meta.url);

test("format fills the tokens it knows and leaves the others in place", () => {
  assert.equal(format("मॉडल लोड हुए: {n}/{m}", { n: 2, m: 2 }), "मॉडल लोड हुए: 2/2");
  assert.equal(format("मॉडल लोड हुए: {n}/{m}", { n: 2 }), "मॉडल लोड हुए: 2/{m}");
  assert.equal(format("कोई टोकन नहीं"), "कोई टोकन नहीं");
});

test("createT returns the key and reports it when the key is unknown", () => {
  const missing = [];
  const t = createT({ a: "x", b: "{n} दिन" }, (key) => missing.push(key));
  assert.equal(t("a"), "x");
  assert.equal(t("b", { n: 3 }), "3 दिन");
  assert.deepEqual(missing, []);
  assert.equal(t("nope"), "nope");
  assert.deepEqual(missing, ["nope"]);
});

test("hi.json holds only non-empty strings and loadDict serves it", async () => {
  const dict = JSON.parse(readFileSync(DICT_URL, "utf8"));
  const entries = Object.entries(dict);
  assert.ok(entries.length > 0, "hi.json is empty");
  for (const [key, value] of entries) {
    assert.equal(typeof value, "string", key);
    assert.ok(value.trim().length > 0, `${key} is empty`);
  }
  const fetchImpl = fakeFetch({ "GET /static/i18n/hi.json": { json: dict } });
  assert.deepEqual(await loadDict(fetchImpl), dict);
  assert.deepEqual(
    fetchImpl.calls.map((c) => `${c.method} ${c.url}`),
    ["GET /static/i18n/hi.json"],
  );
});
