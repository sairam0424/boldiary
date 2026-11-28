import assert from "node:assert/strict";
import { test } from "node:test";
import { createApi } from "../../app/static/modules/api.js";
import { fakeFetch, tick } from "./support/fakes.mjs";

const RECORD = { transcript: "बीपी एक सौ पचास बटा सौ", symptoms: [], danger_signs: [] };
const SPOKEN_TEXT = "बीपी एक सौ पचास बटा सौ";
const TTS_OK = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };

// A route whose answer waits until the test lets it through: the clip is still being made.
function gatedRoute(spec) {
  let open = () => {};
  const gate = new Promise((resolve) => {
    open = resolve;
  });
  return { open, route: async () => (await gate, spec) };
}

const EXTRACT_OK = {
  json: { record: RECORD, readback_hi: SPOKEN_TEXT, red: ["ANC_HIGH_BP"], missing: ["visit_type"] },
};

test("draftEarly answers as soon as the extract does and the clip is still being made", async () => {
  const slow = gatedRoute(TTS_OK);
  const fetchImpl = fakeFetch({ "POST /api/extract": EXTRACT_OK, "POST /api/tts": slow.route });
  const api = createApi({ fetchImpl });
  let settled = false;
  const pending = api.draftEarly({ text: SPOKEN_TEXT, beneficiaryId: "B16" }).then((value) => {
    settled = true;
    return value;
  });
  await tick();
  assert.equal(settled, true, "the draft waited for the clip");
  const result = await pending;
  assert.deepEqual(result.record, RECORD);
  assert.deepEqual(result.red, ["ANC_HIGH_BP"]);
  assert.deepEqual(result.missing, ["visit_type"]);
  assert.equal(result.readback.text, SPOKEN_TEXT);
  assert.deepEqual(
    fetchImpl.calls.map((c) => `${c.method} ${c.url}`),
    ["POST /api/extract", "POST /api/tts"],
    "the clip request starts as soon as the extract answers",
  );
  assert.deepEqual(fetchImpl.calls[1].body, { text: SPOKEN_TEXT });

  slow.open();
  assert.deepEqual(await result.readback.clip, { text: SPOKEN_TEXT, url: "/tts/k1.wav" });
});

test("the clip of an early draft resolves to no url when the voice engine is down", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/extract": EXTRACT_OK,
    "POST /api/tts": { status: 503, json: { error: { code: "tts_unavailable" } } },
  });
  const result = await createApi({ fetchImpl }).draftEarly({ text: "x" });
  assert.deepEqual(result.record, RECORD);
  assert.deepEqual(await result.readback.clip, { text: SPOKEN_TEXT, url: null });
});

test("the clip of an early draft never rejects, so a dropped draft leaves nothing unhandled", async () => {
  const brokenResponse = {
    get ok() {
      throw new Error("not a response");
    },
    json: async () => ({}),
  };
  const fetchImpl = (url) =>
    Promise.resolve(
      url === "/api/extract"
        ? { ok: true, status: 200, json: async () => EXTRACT_OK.json }
        : brokenResponse,
    );
  const result = await createApi({ fetchImpl }).draftEarly({ text: "x" });
  assert.deepEqual(await result.readback.clip, { text: SPOKEN_TEXT, url: null });
});

test("a failed extract starts no clip", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/extract": { status: 422, json: { error: { code: "empty_text" } } },
  });
  await assert.rejects(createApi({ fetchImpl }).draftEarly({ text: " " }));
  assert.equal(fetchImpl.calls.length, 1);
});

test("replyEarly answers with the reply at once and the spoken text carries its own clip promise", async () => {
  const slow = gatedRoute({ json: { key: "k2", url: "/tts/k2.wav", cached: false, engine: "piper" } });
  const fetchImpl = fakeFetch({
    "POST /api/reply": (call) => ({
      json: {
        command: { kind: "patch", ask: null, field: "follow_up_date" },
        record: call.body.record,
        speak_text: "अगली विज़िट बदलकर परसों कर दिया",
        changed: ["follow_up_date"],
        red: [],
        missing: [],
      },
    }),
    "POST /api/tts": slow.route,
  });
  const api = createApi({ fetchImpl });
  let settled = false;
  const pending = api
    .replyEarly({ text: "नहीं, फ़ॉलो-अप परसों", record: RECORD, state: "correcting" })
    .then((value) => {
      settled = true;
      return value;
    });
  await tick();
  assert.equal(settled, true, "the reply waited for the clip");
  const reply = await pending;
  assert.equal(reply.command.kind, "patch");
  assert.deepEqual(reply.changed, ["follow_up_date"]);
  assert.equal(reply.speak.text, "अगली विज़िट बदलकर परसों कर दिया");
  assert.equal(fetchImpl.calls[1].url, "/api/tts");
  slow.open();
  assert.deepEqual(await reply.speak.clip, {
    text: "अगली विज़िट बदलकर परसों कर दिया",
    url: "/tts/k2.wav",
  });
});

test("replyEarly with nothing to say makes no clip request", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/reply": {
      json: { command: { kind: "ignore" }, record: RECORD, speak_text: "", changed: [], red: [], missing: [] },
    },
  });
  const quiet = await createApi({ fetchImpl }).replyEarly({ text: "", record: RECORD, state: "correcting" });
  assert.equal(quiet.speak, null);
  assert.equal(fetchImpl.calls.length, 1);
});

test("draft and reply still wait for their clip, built on the early calls", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/extract": EXTRACT_OK,
    "POST /api/reply": {
      json: { command: { kind: "ignore" }, record: RECORD, speak_text: "ठीक है", changed: [], red: [], missing: [] },
    },
    "POST /api/tts": TTS_OK,
  });
  const api = createApi({ fetchImpl });
  const drafted = await api.draft({ text: "x" });
  assert.deepEqual(drafted.readback, { text: SPOKEN_TEXT, url: "/tts/k1.wav" });
  const replied = await api.reply({ text: "x", record: RECORD, state: "review" });
  assert.deepEqual(replied.speak, { text: "ठीक है", url: "/tts/k1.wav" });
});
