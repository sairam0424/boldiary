import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, ENDPOINTS, createApi } from "../../app/static/modules/api.js";
import { FakeClock, fakeFetch } from "./support/fakes.mjs";

const RECORD = { transcript: "बीपी एक सौ पचास बटा सौ", symptoms: [], danger_signs: [] };
const TTS_OK = (n = "k1") => ({ json: { key: n, url: `/tts/${n}.wav`, cached: false, engine: "piper" } });

function beneficiaries() {
  const demo = [0, 1, 2, -2, 3, 5].map((days, i) => ({
    id: `B${i + 1}`,
    name_hi: `नाम ${i + 1}`,
    name_en: `Name ${i + 1}`,
    category: "antenatal",
    village: "ढाणी",
    is_demo: true,
    due_days: days,
  }));
  const others = Array.from({ length: 11 }, (_, i) => ({
    id: `B${i + 7}`,
    name_hi: `नाम ${i + 7}`,
    name_en: `Name ${i + 7}`,
    category: "child",
    village: "ढाणी",
    is_demo: i === 0,
    due_days: i === 1 ? 4 : null,
  }));
  return [...demo, ...others];
}

test("households keeps the demo cards that carry a due date, including due today", async () => {
  const fetchImpl = fakeFetch({ "GET /api/beneficiaries": { json: beneficiaries() } });
  const rows = await createApi({ fetchImpl }).households();
  assert.equal(beneficiaries().length, 17);
  assert.equal(rows.length, 6);
  assert.ok(rows.every((r) => r.is_demo && r.due_days !== null));
  assert.ok(rows.some((r) => r.due_days === 0));
  assert.deepEqual(
    fetchImpl.calls.map((c) => `${c.method} ${c.url}`),
    ["GET /api/beneficiaries"],
  );
});

test("draft posts the text, then asks for the read-back voice", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/extract": {
      json: { record: RECORD, readback_hi: "बीपी एक सौ पचास बटा सौ", red: ["ANC_HIGH_BP"], missing: ["visit_type"] },
    },
    "POST /api/tts": TTS_OK(),
  });
  const api = createApi({ fetchImpl });
  const result = await api.draft({
    text: "बीपी एक सौ पचास बटा सौ",
    beneficiaryId: "B16",
    wordConf: [{ w: "हाँ", c: 0.31 }],
  });
  const [extract, tts] = fetchImpl.calls;
  assert.equal(extract.method, "POST");
  assert.equal(extract.url, "/api/extract");
  assert.equal(extract.headers["content-type"], "application/json");
  assert.deepEqual(extract.body, {
    text: "बीपी एक सौ पचास बटा सौ",
    beneficiary_id: "B16",
    word_conf: [{ w: "हाँ", c: 0.31 }],
  });
  assert.equal(tts.url, "/api/tts");
  assert.deepEqual(tts.body, { text: "बीपी एक सौ पचास बटा सौ" });
  assert.deepEqual(result, {
    record: RECORD,
    red: ["ANC_HIGH_BP"],
    missing: ["visit_type"],
    readback: { text: "बीपी एक सौ पचास बटा सौ", url: "/tts/k1.wav" },
  });

  fetchImpl.calls.length = 0;
  await api.draft({ text: "x" });
  assert.deepEqual(fetchImpl.calls[0].body, { text: "x" });
});

test("draft still returns the record when the voice engine answers 503", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/extract": { json: { record: RECORD, readback_hi: "ठीक है", red: [], missing: [] } },
    "POST /api/tts": { status: 503, json: { error: { code: "tts_unavailable" } } },
  });
  const result = await createApi({ fetchImpl }).draft({ text: "ठीक है" });
  assert.deepEqual(result.record, RECORD);
  assert.deepEqual(result.readback, { text: "ठीक है", url: null });
});

test("reply sends the data-state name verbatim and speaks the server's answer", async () => {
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
    "POST /api/tts": TTS_OK("k2"),
  });
  const api = createApi({ fetchImpl });
  const confirm = await api.reply({
    text: "हाँ",
    record: RECORD,
    state: "awaiting-confirm",
    wordConf: [{ w: "हाँ", c: 0.9 }],
  });
  assert.deepEqual(fetchImpl.calls[0].body, {
    text: "हाँ",
    record: RECORD,
    state: "awaiting-confirm",
    word_conf: [{ w: "हाँ", c: 0.9 }],
  });
  assert.equal(fetchImpl.calls[0].url, "/api/reply");
  assert.equal(fetchImpl.calls[1].url, "/api/tts");
  assert.deepEqual(fetchImpl.calls[1].body, { text: "अगली विज़िट बदलकर परसों कर दिया" });
  assert.deepEqual(confirm.speak, { text: "अगली विज़िट बदलकर परसों कर दिया", url: "/tts/k2.wav" });
  assert.deepEqual(confirm.changed, ["follow_up_date"]);
  assert.equal(confirm.command.kind, "patch");

  await api.reply({ text: "नहीं, फ़ॉलो-अप परसों", record: RECORD, state: "correcting" });
  assert.equal(fetchImpl.calls[2].body.state, "correcting");
  assert.equal(Object.hasOwn(fetchImpl.calls[2].body, "word_conf"), false);

  const silent = fakeFetch({
    "POST /api/reply": { json: { command: { kind: "ignore" }, record: RECORD, speak_text: "", changed: [], red: [], missing: [] } },
  });
  const quiet = await createApi({ fetchImpl: silent }).reply({ text: "", record: RECORD, state: "correcting" });
  assert.equal(quiet.speak, null);
  assert.equal(silent.calls.length, 1);
});

test("confirm limits the correction counter to 3 and returns the saved id", async () => {
  const fetchImpl = fakeFetch({ "POST /api/visits": { status: 201, json: { id: 7, red: ["ANC_HIGH_BP"] } } });
  const api = createApi({ fetchImpl });
  const saved = await api.confirm({ record: RECORD, via: "voice", corrections: 5 });
  assert.deepEqual(saved, { id: 7, red: ["ANC_HIGH_BP"] });
  assert.equal(fetchImpl.calls[0].url, "/api/visits");
  assert.deepEqual(fetchImpl.calls[0].body, { record: RECORD, confirmed_via: "voice", corrections: 3 });
  await api.confirm({ record: RECORD, via: "button" });
  assert.equal(fetchImpl.calls[1].body.corrections, 0);
});

test("a 422 from the server becomes an ApiError with its code and fields", async () => {
  const fetchImpl = fakeFetch({
    "POST /api/visits": { status: 422, json: { error: { code: "missing_required", fields: ["beneficiary"] } } },
  });
  await assert.rejects(
    createApi({ fetchImpl }).confirm({ record: RECORD, via: "button", corrections: 0 }),
    (error) => {
      assert.ok(error instanceof ApiError);
      assert.equal(error.status, 422);
      assert.equal(error.code, "missing_required");
      assert.deepEqual(error.fields, ["beneficiary"]);
      return true;
    },
  );
});

test("a failed request is code network and a silent server is code timeout after 10 s", async () => {
  const failing = fakeFetch({
    "GET /api/status": () => {
      throw new TypeError("Failed to fetch");
    },
  });
  await assert.rejects(createApi({ fetchImpl: failing }).status(), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 0);
    assert.equal(error.code, "network");
    return true;
  });

  const clock = new FakeClock();
  const hanging = fakeFetch({ "GET /api/status": { hang: true } });
  const api = createApi({
    fetchImpl: hanging,
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
  });
  const pending = assert.rejects(api.status(), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.code, "timeout");
    return true;
  });
  assert.equal(clock.pending, 1);
  clock.advance(9999);
  assert.equal(clock.pending, 1);
  clock.advance(1);
  await pending;
  assert.equal(clock.pending, 0);
});

test("cancel makes no request and every endpoint is a same-origin path", async () => {
  const fetchImpl = fakeFetch({});
  const api = createApi({ fetchImpl });
  assert.deepEqual(await api.cancel(), { ok: true });
  assert.equal(fetchImpl.calls.length, 0);
  assert.ok(Object.isFrozen(api));
  for (const [name, path] of Object.entries(ENDPOINTS)) {
    assert.match(path, /^\/[^/]/, name);
    assert.doesNotMatch(path, /^[a-z][a-z0-9+.-]*:/i, name);
  }
});
