import assert from "node:assert/strict";
import { test } from "node:test";
import { createApi } from "../../app/static/modules/api.js";
import { fakeFetch } from "./support/fakes.mjs";

const RECORD = { transcript: "बीपी एक सौ पचास बटा सौ", symptoms: [], danger_signs: [] };
const SAID = "बीपी एक सौ पचास बटा सौ";
const WORDS = [{ w: "बीपी", c: 0.9, extra: "dropped" }];
const WORDS_SENT = [{ w: "बीपी", c: 0.9 }];
const ALTS = ["बीपी एक सौ पचास", "बीपी एक सौ पचास बटा"];

const routes = () => ({
  "POST /api/extract": {
    json: { record: RECORD, readback_hi: SAID, red: [], missing: [] },
  },
  "POST /api/reply": {
    json: { command: { kind: "ignore" }, record: RECORD, speak_text: "", changed: [], red: [], missing: [] },
  },
  "POST /api/tts": { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } },
});

const rawBodyOf = (fetchImpl, url) => fetchImpl.calls.find((call) => call.url === url).rawBody;

test("draftEarly sends the alternatives next to the text and the word confidences", async () => {
  const fetchImpl = fakeFetch(routes());
  await createApi({ fetchImpl }).draftEarly({
    text: SAID,
    beneficiaryId: "B16",
    wordConf: WORDS,
    alternatives: ALTS,
  });
  assert.deepEqual(fetchImpl.calls[0].body, {
    text: SAID,
    beneficiary_id: "B16",
    word_conf: WORDS_SENT,
    alternatives: ALTS,
  });
});

test("draft (which waits for the clip) sends the alternatives too", async () => {
  const fetchImpl = fakeFetch(routes());
  const result = await createApi({ fetchImpl }).draft({ text: SAID, alternatives: ALTS });
  assert.deepEqual(fetchImpl.calls[0].body, { text: SAID, alternatives: ALTS });
  assert.equal(result.readback.url, "/tts/k1.wav");
});

test("replyEarly sends the alternatives with the record and the state", async () => {
  const fetchImpl = fakeFetch(routes());
  await createApi({ fetchImpl }).replyEarly({
    text: "नहीं, परसों",
    record: RECORD,
    state: "correcting",
    wordConf: WORDS,
    alternatives: ALTS,
  });
  assert.deepEqual(fetchImpl.calls[0].body, {
    text: "नहीं, परसों",
    record: RECORD,
    state: "correcting",
    word_conf: WORDS_SENT,
    alternatives: ALTS,
  });
});

test("reply (which waits for the clip) sends the alternatives too", async () => {
  const fetchImpl = fakeFetch(routes());
  await createApi({ fetchImpl }).reply({ text: "हाँ", record: RECORD, state: "awaiting-confirm", alternatives: ALTS });
  assert.deepEqual(fetchImpl.calls[0].body, {
    text: "हाँ",
    record: RECORD,
    state: "awaiting-confirm",
    alternatives: ALTS,
  });
});

test("no alternatives, an empty list and malformed values send today's exact body, byte for byte", async () => {
  const none = fakeFetch(routes());
  const apiNone = createApi({ fetchImpl: none });
  await apiNone.draftEarly({ text: SAID, beneficiaryId: "B16", wordConf: WORDS });
  await apiNone.replyEarly({ text: "हाँ", record: RECORD, state: "review", wordConf: WORDS });
  const today = {
    extract: rawBodyOf(none, "/api/extract"),
    reply: rawBodyOf(none, "/api/reply"),
  };
  assert.equal(today.extract, JSON.stringify({ text: SAID, beneficiary_id: "B16", word_conf: WORDS_SENT }));
  assert.equal(today.reply, JSON.stringify({ text: "हाँ", record: RECORD, state: "review", word_conf: WORDS_SENT }));

  const malformed = [[], [""], ["  "], [null, 3], "बीपी", 7, {}, null];
  for (const alternatives of malformed) {
    const fetchImpl = fakeFetch(routes());
    const api = createApi({ fetchImpl });
    await api.draftEarly({ text: SAID, beneficiaryId: "B16", wordConf: WORDS, alternatives });
    await api.replyEarly({ text: "हाँ", record: RECORD, state: "review", wordConf: WORDS, alternatives });
    assert.equal(rawBodyOf(fetchImpl, "/api/extract"), today.extract, `extract for ${JSON.stringify(alternatives)}`);
    assert.equal(rawBodyOf(fetchImpl, "/api/reply"), today.reply, `reply for ${JSON.stringify(alternatives)}`);
  }
});

test("a typed draft and a typed reply, which pass no alternatives, keep the plain bodies", async () => {
  const fetchImpl = fakeFetch(routes());
  const api = createApi({ fetchImpl });
  await api.draftEarly({ text: "x" });
  await api.replyEarly({ text: "y", record: RECORD, state: "review" });
  assert.equal(rawBodyOf(fetchImpl, "/api/extract"), JSON.stringify({ text: "x" }));
  assert.equal(rawBodyOf(fetchImpl, "/api/reply"), JSON.stringify({ text: "y", record: RECORD, state: "review" }));
});

test("alternatives are cleaned on the way out: at most four, trimmed, each at most 2000 characters", async () => {
  const fetchImpl = fakeFetch(routes());
  const api = createApi({ fetchImpl });
  await api.draftEarly({
    text: SAID,
    alternatives: [" a ", "", "b", 5, "क".repeat(2500), "d", "e", "f"],
  });
  const sent = fetchImpl.calls[0].body.alternatives;
  assert.equal(sent.length, 4);
  assert.deepEqual(sent.slice(0, 2), ["a", "b"]);
  assert.equal(Array.from(sent[2]).length, 2000);
  assert.equal(sent[3], "d");
});
