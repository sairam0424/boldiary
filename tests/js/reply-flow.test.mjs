import assert from "node:assert/strict";
import { test } from "node:test";
import {
  applyReply,
  draftAfterReply,
} from "../../app/static/modules/reply-flow.js";

const RED_HEADACHE = Object.freeze({
  code: "ANC_HEADACHE_VISION",
  level: "red",
  source_quote: "तेज़ सिरदर्द",
  sources: ["lexicon"],
});
const CHECK_BP = Object.freeze({
  code: "ANC_HIGH_BP",
  level: "check",
  source_quote: "एक सौ चालीस बटा नब्बे",
  sources: ["rule"],
});
const RED_BP = Object.freeze({ ...CHECK_BP, level: "red" });

const record = (dangerSigns = []) => ({ transcript: "रिपोर्ट", danger_signs: dangerSigns });
const draftWith = (danger = []) =>
  Object.freeze({
    record: record(danger),
    red: danger.filter((f) => f.level === "red").map((f) => f.code),
    missing: [],
    readback: { text: "पढ़ा हुआ", url: null },
    transcript: "रिपोर्ट",
    source: "typed",
    danger,
  });
const reply = ({ command, dangerSigns = [], speak = null, changed = [] }) => ({
  command,
  record: record(dangerSigns),
  red: dangerSigns.filter((f) => f.level === "red").map((f) => f.code),
  missing: [],
  changed,
  speak,
});
const ASK_MULTI = { kind: "ask", ask: "one_at_a_time" };
const SPOKEN = { text: "ख़तरे का संकेत: तेज़ सिरदर्द", url: "/tts/a.wav" };

test("an ask reply that heard a red sign puts the sign in the draft, record and red list", () => {
  const before = draftWith();
  const { draft, grew } = draftAfterReply(
    before,
    reply({ command: ASK_MULTI, dangerSigns: [RED_HEADACHE] }),
    { isPatch: false },
  );
  assert.equal(grew, true);
  assert.deepEqual(draft.danger, [RED_HEADACHE]);
  assert.deepEqual(draft.record.danger_signs, [RED_HEADACHE]);
  assert.deepEqual(draft.red, ["ANC_HEADACHE_VISION"]);
  assert.equal(draft.readback, before.readback);
  assert.deepEqual(before.danger, []);
});

test("an ask reply that heard nothing new leaves the draft exactly as it was", () => {
  const before = draftWith([RED_HEADACHE]);
  const { draft, grew } = draftAfterReply(
    before,
    reply({ command: ASK_MULTI, dangerSigns: [RED_HEADACHE] }),
    { isPatch: false },
  );
  assert.equal(grew, false);
  assert.equal(draft, before);
});

test("a check sign that the reply raises to red counts as new", () => {
  const before = draftWith([CHECK_BP]);
  const { draft, grew } = draftAfterReply(
    before,
    reply({ command: ASK_MULTI, dangerSigns: [RED_BP] }),
    { isPatch: false },
  );
  assert.equal(grew, true);
  assert.deepEqual(draft.danger, [RED_BP]);
});

test("a patch reply always adopts the record and never drops a sign already shown", () => {
  const before = draftWith([RED_HEADACHE]);
  const { draft, grew } = draftAfterReply(before, reply({ command: { kind: "patch" } }), {
    isPatch: true,
  });
  assert.equal(grew, false);
  assert.deepEqual(draft.danger, [RED_HEADACHE]);
  assert.deepEqual(draft.record.danger_signs, []);
});

test("a reply without a record cannot break the page", () => {
  const before = draftWith();
  const { draft, grew } = draftAfterReply(before, { command: { kind: "ignore" } }, { isPatch: false });
  assert.equal(grew, false);
  assert.equal(draft, before);
});

function harness(draft, { spoken = true } = {}) {
  const log = [];
  let current = draft;
  let seq = 1;
  const io = {
    getDraft: () => current,
    seq: () => seq,
    adopt: (next, options) => {
      current = next;
      log.push(["adopt", next.danger.map((f) => f.code), options.counted]);
    },
    flash: (fields) => log.push(["flash", fields]),
    speak: async (item) => {
      log.push(["speak", item.text]);
      return spoken;
    },
    toast: (key) => log.push(["toast", key]),
    stopSpeech: () => log.push(["stop-speech"]),
    save: async (via) => log.push(["save", via]),
    backToAwaiting: () => log.push(["back"]),
  };
  return { io, log, bumpSeq: () => (seq += 1) };
}

test("a two-field reply with a red sign: show it, speak the reply, then the toast", async () => {
  const { io, log } = harness(draftWith());
  await applyReply(
    reply({ command: ASK_MULTI, dangerSigns: [RED_HEADACHE], speak: SPOKEN }),
    "button",
    io,
  );
  assert.deepEqual(log, [
    ["adopt", ["ANC_HEADACHE_VISION"], false],
    ["speak", SPOKEN.text],
    ["toast", "correct.multi"],
    ["back"],
  ]);
});

test("every ask that carries spoken text is spoken, then toasted", async () => {
  for (const [ask, key] of [
    ["which_field", "correct.unclear"],
    ["need_value", "field.required"],
    ["repeat", "mic.no_speech"],
    ["reask", "confirm.prompt"],
  ]) {
    const { io, log } = harness(draftWith());
    await applyReply(reply({ command: { kind: "ask", ask }, speak: SPOKEN }), "voice", io);
    assert.deepEqual(log, [["speak", SPOKEN.text], ["toast", key], ["back"]], ask);
  }
});

test("an ask without spoken text only toasts", async () => {
  const { io, log } = harness(draftWith());
  await applyReply(reply({ command: ASK_MULTI }), "button", io);
  assert.deepEqual(log, [["toast", "correct.multi"], ["back"]]);
});

test("a patch is adopted and counted, flashed, spoken and gives no toast", async () => {
  const { io, log } = harness(draftWith());
  await applyReply(
    reply({
      command: { kind: "patch" },
      changed: ["follow_up_date"],
      speak: { text: "अगली विज़िट बदलकर परसों कर दिया", url: null },
    }),
    "voice",
    io,
  );
  assert.deepEqual(log, [
    ["adopt", [], true],
    ["flash", ["follow_up_date"]],
    ["speak", "अगली विज़िट बदलकर परसों कर दिया"],
    ["back"],
  ]);
});

test("a confirm that carries a spoken request is spoken before the save is tried", async () => {
  const { io, log } = harness(draftWith());
  await applyReply(
    reply({ command: { kind: "confirm" }, speak: { text: "यह जानकारी ज़रूरी है", url: null } }),
    "voice",
    io,
  );
  assert.deepEqual(log, [["speak", "यह जानकारी ज़रूरी है"], ["save", "voice"]]);
});

test("a plain confirm saves at once", async () => {
  const { io, log } = harness(draftWith());
  await applyReply(reply({ command: { kind: "confirm" } }), "button", io);
  assert.deepEqual(log, [["save", "button"]]);
});

test("stop ends the speech and an unknown command is ignored", async () => {
  const stopped = harness(draftWith());
  await applyReply(reply({ command: { kind: "stop_tts" } }), "voice", stopped.io);
  assert.deepEqual(stopped.log, [["stop-speech"], ["back"]]);
  const unknown = harness(draftWith());
  await applyReply(reply({ command: { kind: "something_new" } }), "voice", unknown.io);
  assert.deepEqual(unknown.log, [["back"]]);
});

test("speech that something newer took over ends the flow quietly", async () => {
  const { io, log } = harness(draftWith(), { spoken: false });
  await applyReply(reply({ command: ASK_MULTI, speak: SPOKEN }), "voice", io);
  assert.deepEqual(log, [["speak", SPOKEN.text]]);
});

test("a draft that was replaced while the reply was spoken gets no toast and no save", async () => {
  const { io, log, bumpSeq } = harness(draftWith());
  const speak = io.speak;
  io.speak = async (item) => {
    const result = await speak(item);
    bumpSeq();
    return result;
  };
  await applyReply(reply({ command: { kind: "confirm" }, speak: SPOKEN }), "voice", io);
  assert.deepEqual(log, [["speak", SPOKEN.text]]);
});

test("a reply that lands after the draft was cancelled does nothing", async () => {
  const { io, log } = harness(null);
  await applyReply(reply({ command: ASK_MULTI, speak: SPOKEN }), "button", io);
  assert.deepEqual(log, []);
});
