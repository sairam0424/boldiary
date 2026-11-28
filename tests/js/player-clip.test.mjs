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
const CLIP_WAIT_MS = 4000;

beforeEach(() => FakeAudioContext.reset());

function deferred() {
  let resolve = () => {};
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

function setup(routes = { "GET /tts/k1.wav": { bytes: new ArrayBuffer(16) } }) {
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

test("playback waits for the clip when it plays, then plays that clip", async () => {
  const { player, hub, speech } = setup();
  const clip = deferred();
  const done = player.play({ text: TEXT, clip: clip.promise });
  await tick();
  assert.equal(hub.ensure().sources.length, 0, "nothing plays before the clip is ready");
  assert.equal(speech.utterances.length, 0);
  clip.resolve({ text: TEXT, url: "/tts/k1.wav" });
  await tick();
  const [source] = hub.ensure().sources;
  assert.equal(source.started, 1);
  source.onended();
  assert.equal(await done, "ended");
  assert.equal(speech.utterances.length, 0);
});

test("a stop while the clip is still being made sticks: nothing plays when the clip arrives", async () => {
  const { player, hub, speech, clock } = setup();
  const clip = deferred();
  const done = player.play({ text: TEXT, clip: clip.promise });
  await tick();
  player.stop();
  assert.equal(await done, "stopped");
  clip.resolve({ text: TEXT, url: "/tts/k1.wav" });
  await tick();
  assert.equal(hub.ensure().sources.length, 0);
  assert.equal(speech.utterances.length, 0);
  assert.equal(clock.pending, 0, "the wait for the clip leaves no timer behind");
});

test("a clip without a url falls back to the browser voice", async () => {
  const { player, hub, speech } = setup();
  const done = player.play({ text: TEXT, clip: Promise.resolve({ text: TEXT, url: null }) });
  await tick();
  assert.equal(hub.ensure().sources.length, 0);
  assert.equal(speech.utterances.length, 1);
  assert.equal(speech.utterances[0].text, TEXT);
  speech.utterances[0].onend();
  assert.equal(await done, "ended");
});

test("a clip promise that rejects falls back to the browser voice", async () => {
  const { player, speech } = setup();
  const done = player.play({ text: TEXT, clip: Promise.reject(new Error("synthesis failed")) });
  await tick();
  assert.equal(speech.utterances.length, 1);
  speech.utterances[0].onend();
  assert.equal(await done, "ended");
});

test("a clip that is late is not waited for: the browser voice speaks and the late clip stays silent", async () => {
  const { player, hub, speech, clock } = setup();
  const clip = deferred();
  const done = player.play({ text: TEXT, clip: clip.promise });
  await tick();
  clock.advance(CLIP_WAIT_MS - 1);
  await tick();
  assert.equal(speech.utterances.length, 0);
  clock.advance(1);
  await tick();
  assert.equal(speech.utterances.length, 1, "the browser voice takes over once the wait is up");
  clip.resolve({ text: TEXT, url: "/tts/k1.wav" });
  await tick();
  assert.equal(hub.ensure().sources.length, 0, "a late clip never plays on top of the voice");
  speech.utterances[0].onend();
  assert.equal(await done, "ended");
});

test("a clip that arrives in time cancels the wait timer", async () => {
  const { player, clock } = setup();
  const done = player.play({ text: TEXT, clip: Promise.resolve({ text: TEXT, url: "/tts/k1.wav" }) });
  await tick();
  assert.equal(clock.pending, 1, "only the give-up timer of the playing clip is left");
  player.stop();
  assert.equal(await done, "stopped");
  assert.equal(clock.pending, 0);
});

test("muted playback does not wait for the clip", async () => {
  const { player } = setup();
  player.setMuted(true);
  assert.equal(await player.play({ text: TEXT, clip: new Promise(() => {}) }), "muted");
});

test("an item with a url and no clip plays as before", async () => {
  const { player, hub } = setup();
  const done = player.play({ url: "/tts/k1.wav", text: TEXT });
  await tick();
  const [source] = hub.ensure().sources;
  assert.equal(source.started, 1);
  source.onended();
  assert.equal(await done, "ended");
});
