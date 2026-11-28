import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { AudioHub } from "../../app/static/modules/mic.js";
import { Player } from "../../app/static/modules/player.js";
import {
  FakeAudioContext,
  FakeClock,
  FakeSpeech,
  FakeUtterance,
  fakeFetch,
  tick,
} from "./support/fakes.mjs";

const LOCAL_HI = { name: "हिन्दी (स्थानीय)", lang: "hi-IN", localService: true };
const TEXT = "सही है, सेव कीजिए";

beforeEach(() => FakeAudioContext.reset());

// A route whose answer waits until the test lets it through, so a stop can land mid-load.
function gatedRoute(spec) {
  let open = () => {};
  const gate = new Promise((resolve) => {
    open = resolve;
  });
  return { open, route: async () => (await gate, spec) };
}

function setup(routes) {
  const clock = new FakeClock();
  const hub = new AudioHub({ AudioContextImpl: FakeAudioContext });
  const speech = new FakeSpeech([LOCAL_HI]);
  const player = new Player({
    hub,
    fetchImpl: fakeFetch(routes),
    speech,
    UtteranceImpl: FakeUtterance,
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
  });
  return { clock, hub, speech, player };
}

test("a stop during the fetch ends the run and no sound starts when the clip arrives", async () => {
  const slow = gatedRoute({ bytes: new ArrayBuffer(16) });
  const { player, hub, speech, clock } = setup({ "GET /tts/k1.wav": slow.route });
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  player.stop();
  assert.equal(await done, "stopped");
  slow.open();
  await tick();
  assert.equal(hub.ensure().sources.length, 0);
  assert.equal(speech.utterances.length, 0);
  assert.equal(clock.pending, 0);
});

test("a stop during the decode ends the run and no sound starts when the decode finishes", async () => {
  const { player, hub, speech, clock } = setup({
    "GET /tts/k1.wav": { bytes: new ArrayBuffer(16) },
  });
  const ctx = hub.ensure();
  let finishDecode = () => {};
  ctx.decodeAudioData = () =>
    new Promise((resolve) => {
      finishDecode = () => resolve({ duration: 1.2 });
    });
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  player.stop();
  assert.equal(await done, "stopped");
  finishDecode();
  await tick();
  assert.equal(ctx.sources.length, 0);
  assert.equal(speech.utterances.length, 0);
  assert.equal(clock.pending, 0);
});

test("a clip that fails to load after a stop does not fall back to the browser voice", async () => {
  const slow = gatedRoute({ status: 404, json: { error: { code: "not_found" } } });
  const { player, speech } = setup({ "GET /tts/gone.wav": slow.route });
  const done = player.play({ url: "/tts/gone.wav", text: TEXT });
  await tick();
  player.stop();
  assert.equal(await done, "stopped");
  slow.open();
  await tick();
  assert.equal(speech.utterances.length, 0);
});

test("a stop after the sound started halts that one source and leaves no timer behind", async () => {
  const { player, hub, clock } = setup({ "GET /tts/k1.wav": { bytes: new ArrayBuffer(16) } });
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  const [source] = hub.ensure().sources;
  assert.equal(source.started, 1);
  player.stop();
  assert.equal(await done, "stopped");
  assert.equal(source.stopped, 1);
  assert.equal(clock.pending, 0);
  player.stop();
  assert.equal(source.stopped, 1);
});

test("a second play after a stop during the load plays once and the first load stays silent", async () => {
  const first = gatedRoute({ bytes: new ArrayBuffer(16) });
  let calls = 0;
  const { player, hub } = setup({
    "GET /tts/k1.wav": (call) => (++calls === 1 ? first.route(call) : { bytes: new ArrayBuffer(16) }),
  });
  const stopped = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  player.stop();
  assert.equal(await stopped, "stopped");

  const second = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  const ctx = hub.ensure();
  assert.equal(ctx.sources.length, 1);
  first.open();
  await tick();
  assert.equal(ctx.sources.length, 1);
  assert.equal(ctx.sources[0].started, 1);
  ctx.sources[0].onended();
  assert.equal(await second, "ended");
});

test("a stop during the wait for a browser voice ends the run and nothing is spoken", async () => {
  const clock = new FakeClock();
  const speech = new FakeSpeech([]);
  const player = new Player({
    hub: new AudioHub({ AudioContextImpl: FakeAudioContext }),
    fetchImpl: fakeFetch({}),
    speech,
    UtteranceImpl: FakeUtterance,
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
  });
  const done = player.play({ url: null, text: TEXT });
  await tick();
  player.stop();
  assert.equal(await done, "stopped");
  speech.voices = [LOCAL_HI];
  speech.emit("voiceschanged");
  await tick();
  assert.equal(speech.utterances.length, 0);
  assert.equal(clock.pending, 0);
});
