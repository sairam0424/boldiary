// The About sheet's sample picker, the pure part: which demo clips to offer and in what order. The module takes
// the public /api/fixtures list (it carries no spoken text, by design) and returns fresh {id, label_hi, label_en}
// entries. Nothing here touches a browser, a network or the page: plain objects go in, plain objects come out.
// The real manifest is read once, so the three story ids are checked against the clips the page really ships.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  STORY_IDS,
  chooseSamples,
  isStoryId,
} from "../../app/static/modules/sample-picker.js";
import * as surface from "../../app/static/modules/sample-picker.js";

const SOURCE = readFileSync(
  new URL("../../app/static/modules/sample-picker.js", import.meta.url),
  "utf8",
);
const MANIFEST = JSON.parse(
  readFileSync(
    new URL("../../fixtures/audio/manifest.json", import.meta.url),
    "utf8",
  ),
);
const [LAXMI, FOLLOWUP, NO_FEVER] = [
  "demo_visit_laxmi",
  "followup_corrected",
  "no_fever",
];
const ROW = (id) => MANIFEST.clips.find((c) => c.id === id);

// What /api/fixtures lists for a manifest row: the fields of FixtureClip.public() in app/voice/fixtures.py.
const listed = (r) => ({
  id: r.id,
  label_hi: r.label_hi,
  label_en: r.label_en,
  mode: r.mode,
  duration_ms: r.duration_ms,
  origin: r.origin,
});
const API = MANIFEST.clips.map(listed);

// A listed clip made by hand; a test overrides one field to make it wrong.
const clip = (id, extra = {}) => ({
  id,
  label_hi: `hi ${id}`,
  label_en: `en ${id}`,
  mode: "report",
  duration_ms: 1000,
  origin: "piper",
  ...extra,
});
const ids = (list) => list.map((entry) => entry.id);
const THREE = [clip(LAXMI), clip(FOLLOWUP), clip(NO_FEVER)];

// The module with another constant on its first line, to prove that the one constant drives everything.
async function withStoryIds(storyIds) {
  const pattern = /export const STORY_IDS = Object\.freeze\(\[[^\]]*\]\);/g;
  assert.equal(SOURCE.match(pattern).length, 1);
  const text = SOURCE.replace(
    pattern,
    `export const STORY_IDS = Object.freeze(${JSON.stringify(storyIds)});`,
  );
  const url = `data:text/javascript;base64,${Buffer.from(text).toString("base64")}`;
  return import(url);
}

const FORBIDDEN =
  /\b(document|window|fetch|innerHTML|import|require|navigator)\b/g;
const forbiddenIn = (text) => text.match(FORBIDDEN) ?? [];

test("the three story ids are real report clips of the manifest, each with both labels", () => {
  assert.deepEqual(STORY_IDS, [LAXMI, FOLLOWUP, NO_FEVER]);
  for (const id of STORY_IDS) {
    const r = ROW(id);
    assert.ok(r, `${id} is in fixtures/audio/manifest.json`);
    assert.equal(r.mode, "report", id);
    assert.ok(r.label_hi.trim() && r.label_en.trim(), id);
  }
  // The story: one danger clip, then a normal visit and a negation where the banner must stay away.
  assert.deepEqual(
    STORY_IDS.map((id) => ROW(id).expect.danger),
    [true, false, false],
  );
});

test("STORY_IDS is one frozen list, written once at the top, naming the spare clip", () => {
  assert.equal(Object.isFrozen(STORY_IDS), true);
  const head = SOURCE.slice(0, SOURCE.indexOf("export const STORY_IDS"));
  assert.match(head, /danger_bp/);
  assert.match(head, /real engine/);
  assert.equal(SOURCE.split("export const STORY_IDS").length, 2);
});

test("the real API list gives the three stories, in story order, with the manifest labels", () => {
  assert.equal(API.length, MANIFEST.clips.length);
  assert.deepEqual(
    chooseSamples(API),
    STORY_IDS.map((id) => ({
      id,
      label_hi: ROW(id).label_hi,
      label_en: ROW(id).label_en,
    })),
  );
});

test("the spare danger clip and every non-report clip never appear from the real list", () => {
  const out = ids(chooseSamples(API));
  for (const id of ["danger_bp", "demo_correction_followup", "demo_confirm_haan", "silence"]) {
    assert.equal(out.includes(id), false, id);
  }
});

test("the order follows STORY_IDS whatever the order of the API", () => {
  const decoy = clip("danger_bp");
  const orders = [
    [LAXMI, FOLLOWUP, NO_FEVER],
    [NO_FEVER, FOLLOWUP, LAXMI],
    [FOLLOWUP, NO_FEVER, LAXMI],
    [NO_FEVER, LAXMI, FOLLOWUP],
    [FOLLOWUP, LAXMI, NO_FEVER],
    [LAXMI, NO_FEVER, FOLLOWUP],
  ];
  for (const order of orders) {
    const list = [decoy, ...order.map((id) => clip(id))];
    assert.deepEqual(ids(chooseSamples(list)), STORY_IDS, order.join());
    assert.deepEqual(ids(chooseSamples([...list].reverse())), STORY_IDS);
  }
});

test("ids the API does not list are skipped, and the rest keep their order", () => {
  assert.deepEqual(ids(chooseSamples([clip(NO_FEVER), clip(LAXMI)])), [LAXMI, NO_FEVER]);
  assert.deepEqual(ids(chooseSamples([clip(FOLLOWUP)])), [FOLLOWUP]);
  assert.deepEqual(chooseSamples([clip("danger_bp"), clip("silence")]), []);
  assert.deepEqual(chooseSamples([]), []);
});

test("a story clip that is not a report clip is skipped, wherever it sits in the list", () => {
  for (const mode of ["correct", "confirm", "", "REPORT", "Report", " report", undefined, null, 1]) {
    for (const id of STORY_IDS) {
      const list = THREE.map((c) => (c.id === id ? { ...c, mode } : c));
      assert.deepEqual(
        ids(chooseSamples(list)),
        STORY_IDS.filter((other) => other !== id),
        `${id} with mode ${String(mode)}`,
      );
    }
  }
  const noMode = THREE.map((c) => ({ id: c.id, label_hi: c.label_hi, label_en: c.label_en }));
  assert.deepEqual(chooseSamples(noMode), []);
});

test("a clip with a missing, empty or non-text label is skipped, never given an invented one", () => {
  const bad = [undefined, null, "", "   ", "\n\t", 7, true, {}, []];
  for (const field of ["label_hi", "label_en"]) {
    for (const value of bad) {
      for (const id of STORY_IDS) {
        const list = THREE.map((c) => (c.id === id ? { ...c, [field]: value } : c));
        assert.deepEqual(
          ids(chooseSamples(list)),
          STORY_IDS.filter((other) => other !== id),
          `${id} with ${field} ${JSON.stringify(value)}`,
        );
      }
    }
    const absent = clip(LAXMI);
    delete absent[field];
    assert.deepEqual(ids(chooseSamples([absent, clip(NO_FEVER)])), [NO_FEVER], field);
  }
});

test("duplicate ids collapse to one entry, the first listing, as the page's own clip lookup does", () => {
  const twice = chooseSamples([clip(LAXMI, { label_en: "first" }), clip(LAXMI, { label_en: "second" }), clip(NO_FEVER)]);
  assert.deepEqual(ids(twice), [LAXMI, NO_FEVER]);
  assert.equal(twice[0].label_en, "first");
  assert.deepEqual(ids(chooseSamples([...THREE, ...THREE, ...THREE])), STORY_IDS);
  // The first listing decides: a first listing that is not a report clip is not rescued by a later one.
  assert.deepEqual(ids(chooseSamples([clip(LAXMI, { mode: "correct" }), clip(LAXMI)])), []);
});

test("null, undefined and anything that is not an array give an empty list and never throw", () => {
  const notLists = [null, undefined, "", LAXMI, 0, 3, true, {}, { length: 1, 0: clip(LAXMI) }, new Map([[LAXMI, clip(LAXMI)]]), () => THREE];
  for (const value of notLists) {
    assert.deepEqual(chooseSamples(value), [], String(typeof value));
  }
  assert.deepEqual(chooseSamples(), []);
});

test("entries without an id, and entries that are not objects, are ignored", () => {
  const junk = [null, undefined, 0, "", LAXMI, 7, true, [], {}, { id: null }, { id: undefined }, { id: 3 }, { label_hi: "x", label_en: "y", mode: "report" }];
  assert.deepEqual(chooseSamples(junk), []);
  assert.deepEqual(ids(chooseSamples([...junk, ...THREE, ...junk])), STORY_IDS);
  assert.deepEqual(chooseSamples([{ id: String(LAXMI) + " ", mode: "report", label_hi: "a", label_en: "b" }]), []);
});

test("never more than three entries, even if the constant is given a fourth story", async () => {
  assert.equal(chooseSamples(API).length, 3);
  const four = [...STORY_IDS, "danger_bp"];
  const variant = await withStoryIds(four);
  assert.deepEqual(variant.STORY_IDS, four);
  const out = variant.chooseSamples(API);
  assert.equal(out.length, 3);
  assert.deepEqual(ids(out), STORY_IDS);
});

test("the one constant decides what is offered: drop a story from it and the clip is gone", async () => {
  const variant = await withStoryIds([LAXMI, NO_FEVER]);
  assert.deepEqual(ids(variant.chooseSamples(API)), [LAXMI, NO_FEVER]);
  const swapped = await withStoryIds(["danger_bp", FOLLOWUP, NO_FEVER]);
  assert.deepEqual(ids(swapped.chooseSamples(API)), ["danger_bp", FOLLOWUP, NO_FEVER]);
  assert.equal(swapped.isStoryId("danger_bp"), true);
  assert.equal(swapped.isStoryId(LAXMI), false);
});

test("the entries are fresh copies with exactly three fields; the input is left alone", () => {
  const input = Object.freeze(THREE.map((c) => Object.freeze({ ...c })));
  const before = JSON.stringify(input);
  const first = chooseSamples(input);
  for (const entry of first) {
    assert.deepEqual(Object.keys(entry), ["id", "label_hi", "label_en"]);
    assert.equal(input.includes(entry), false);
  }
  for (const entry of first) {
    entry.id = "changed";
    entry.label_hi = "changed";
    entry.label_en = "changed";
    entry.extra = "changed";
  }
  first.pop();
  first.push("changed");
  assert.equal(JSON.stringify(input), before);
  const second = chooseSamples(input);
  assert.deepEqual(ids(second), STORY_IDS);
  assert.deepEqual(second.map((e) => e.label_en), THREE.map((c) => c.label_en));
  assert.notEqual(second, first);
  assert.notEqual(second[0], chooseSamples(input)[0]);
});

test("isStoryId is true for the three story ids and nothing else", () => {
  for (const id of STORY_IDS) assert.equal(isStoryId(id), true, id);
  const not = ["danger_bp", "silence", "demo_correction_followup", "", " ", "DEMO_VISIT_LAXMI", ` ${NO_FEVER}`, `${NO_FEVER} `, "no_fever.wav", "demo_visit", "constructor", "__proto__", "0", "length"];
  for (const id of not) assert.equal(isStoryId(id), false, JSON.stringify(id));
});

test("isStoryId rejects every non-string, including things that print like a story id", () => {
  const not = [undefined, null, 0, 1, NaN, true, false, {}, [], [NO_FEVER], { id: NO_FEVER }, { toString: () => NO_FEVER }, new String(NO_FEVER), Symbol(NO_FEVER), () => NO_FEVER];
  for (const value of not) assert.equal(isStoryId(value), false, typeof value);
  assert.equal(isStoryId(), false);
});

test("the module exports exactly its three names and stays within 60 lines", () => {
  const lines = SOURCE.split("\n").length - (SOURCE.endsWith("\n") ? 1 : 0);
  assert.ok(lines <= 60, `${lines} lines`);
  assert.deepEqual(Object.keys(surface).sort(), [
    "STORY_IDS",
    "chooseSamples",
    "isStoryId",
  ]);
});

test("the module has no page, network or module access: no document, window, fetch, innerHTML or import", () => {
  assert.deepEqual(forbiddenIn(SOURCE), []);
});

test("the static guard itself sees every word it names", () => {
  const snippets = {
    document: "document.getElementById('x')",
    window: "window.location",
    fetch: "await fetch(url)",
    innerHTML: "node.innerHTML = text",
    import: 'import { x } from "./x.js";',
    "dynamic import": 'await import("./x.js")',
    require: 'require("fs")',
    navigator: "navigator.onLine",
  };
  for (const [name, text] of Object.entries(snippets)) {
    assert.equal(forbiddenIn(text).length >= 1, true, name);
  }
  assert.deepEqual(forbiddenIn("export const clean = (fixtures) => fixtures;"), []);
});
