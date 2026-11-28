import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { AudioHub } from "../../app/static/modules/mic.js";
import { Player, TtsUnavailable } from "../../app/static/modules/player.js";
import {
  FakeAudioContext,
  FakeClock,
  FakeSpeech,
  FakeUtterance,
  fakeFetch,
  tick,
} from "./support/fakes.mjs";

const LOCAL_HI = { name: "हिन्दी (स्थानीय)", lang: "hi-IN", localService: true };
const NETWORK_HI = { name: "हिन्दी (नेटवर्क)", lang: "hi-IN", localService: false };
const LOCAL_EN = { name: "English", lang: "en-US", localService: true };
const WAV_ROUTE = { "GET /tts/k1.wav": { bytes: new ArrayBuffer(16) } };
const TEXT = "सही है, सेव कीजिए";

beforeEach(() => FakeAudioContext.reset());

function setup({ routes = {}, voices = [LOCAL_HI] } = {}) {
  const clock = new FakeClock();
  const hub = new AudioHub({ AudioContextImpl: FakeAudioContext });
  const fetchImpl = fakeFetch(routes);
  const speech = new FakeSpeech(voices);
  const player = new Player({
    hub,
    fetchImpl,
    speech,
    UtteranceImpl: FakeUtterance,
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
  });
  return { clock, hub, fetchImpl, speech, player };
}

test("play fetches, decodes and starts one source, then resolves ended", async () => {
  const { player, hub, fetchImpl, speech, clock } = setup({ routes: WAV_ROUTE });
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  const ctx = hub.ensure();
  assert.equal(ctx.sources.length, 1);
  const [source] = ctx.sources;
  assert.equal(source.started, 1);
  assert.deepEqual(source.connections, [ctx.destination]);
  assert.equal(source.buffer.duration, 1.2);
  source.onended();
  assert.equal(await done, "ended");
  assert.deepEqual(
    fetchImpl.calls.map((c) => `${c.method} ${c.url}`),
    ["GET /tts/k1.wav"],
  );
  assert.equal(speech.touches, 0);
  assert.equal(clock.pending, 0);
});

test("stop halts the source and resolves stopped", async () => {
  const { player, hub } = setup({ routes: WAV_ROUTE });
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  const [source] = hub.ensure().sources;
  player.stop();
  assert.equal(await done, "stopped");
  assert.equal(source.stopped, 1);
  source.onended?.();
  player.stop();
  assert.equal(source.stopped, 1);
});

test("without onended the player gives up after the clip length plus 1.5 s", async () => {
  const { player, hub, clock } = setup({ routes: WAV_ROUTE });
  hub.ensure().decodedDuration = 2;
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  const [source] = hub.ensure().sources;
  clock.advance(3499);
  assert.equal(source.stopped, 0);
  clock.advance(1);
  assert.equal(await done, "timeout");
  assert.equal(source.stopped, 1);
});

test("no clip, or a missing one, is spoken with a local Hindi voice", async () => {
  const { player, speech, fetchImpl } = setup({
    routes: { "GET /tts/gone.wav": { status: 404, json: { error: { code: "not_found" } } } },
    voices: [LOCAL_EN, NETWORK_HI, LOCAL_HI],
  });
  const first = player.play({ url: null, text: TEXT });
  await tick();
  const [utterance] = speech.utterances;
  assert.equal(utterance.text, TEXT);
  assert.equal(utterance.voice, LOCAL_HI);
  assert.equal(utterance.lang, "hi-IN");
  assert.equal(fetchImpl.calls.length, 0);
  utterance.onend();
  assert.equal(await first, "ended");

  const second = player.play({ url: "/tts/gone.wav", text: TEXT });
  await tick();
  assert.equal(fetchImpl.calls.length, 1);
  assert.equal(speech.utterances.length, 2);
  speech.utterances[1].onend();
  assert.equal(await second, "ended");
});

test("a network voice is never used for the read-back", async () => {
  const { player, speech } = setup({ voices: [NETWORK_HI, LOCAL_EN] });
  let settled = false;
  const outcome = player.play({ url: null, text: TEXT }).then(
    (value) => value,
    (error) => error,
  );
  outcome.then(() => {
    settled = true;
  });
  await tick();
  assert.equal(settled, true, "play must refuse at once when only a network voice exists");
  assert.equal(speech.utterances.length, 0);
  assert.ok((await outcome) instanceof TtsUnavailable);
});

test("with no voice yet the player waits one second for voiceschanged, then gives up", async () => {
  const waiting = setup({ voices: [] });
  const gaveUp = assert.rejects(waiting.player.play({ url: null, text: TEXT }), (error) => {
    assert.ok(error instanceof TtsUnavailable);
    return true;
  });
  await tick();
  waiting.clock.advance(999);
  assert.equal(waiting.speech.utterances.length, 0);
  waiting.clock.advance(1);
  await gaveUp;

  const late = setup({ voices: [] });
  const spoken = late.player.play({ url: null, text: TEXT });
  await tick();
  late.speech.voices = [LOCAL_HI];
  late.speech.emit("voiceschanged");
  await tick();
  assert.equal(late.speech.utterances.length, 1);
  late.speech.utterances[0].onend();
  assert.equal(await spoken, "ended");
});

test("a muted player plays nothing and touches neither the network nor the speech engine", async () => {
  const { player, fetchImpl, speech } = setup({ routes: WAV_ROUTE });
  assert.equal(player.muted, false);
  player.setMuted(true);
  assert.equal(player.muted, true);
  assert.equal(await player.play({ url: "/tts/k1.wav", text: TEXT }), "muted");
  assert.equal(fetchImpl.calls.length, 0);
  assert.equal(speech.touches, 0);
  player.setMuted(false);
  assert.equal(player.muted, false);
});
