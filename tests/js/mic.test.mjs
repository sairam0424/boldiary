import assert from "node:assert/strict";
import { after, before, beforeEach, test } from "node:test";
import { AudioHub, MicCapture } from "../../app/static/modules/mic.js";
import {
  FakeAudioContext,
  FakeAudioWorkletNode,
  fakeMediaDevices,
} from "./support/fakes.mjs";

const WORKLET_URL = "/static/audio-worklet.js";

before(() => {
  globalThis.AudioWorkletNode = FakeAudioWorkletNode;
});
after(() => {
  delete globalThis.AudioWorkletNode;
});
beforeEach(() => FakeAudioContext.reset());

const newHub = () => new AudioHub({ AudioContextImpl: FakeAudioContext });

test("the hub builds one low-latency context and has resumed it before ensure returns", () => {
  const hub = newHub();
  const ctx = hub.ensure();
  assert.ok(ctx instanceof FakeAudioContext);
  assert.deepEqual(ctx.options, { latencyHint: "interactive" });
  assert.ok(ctx.resumeCalls >= 1);
  assert.equal(hub.ensure(), ctx);
  assert.equal(FakeAudioContext.instances.length, 1);
});

test("start asks for mono audio with processing on, and raw turns the processing off", async () => {
  const devices = fakeMediaDevices();
  const capture = new MicCapture({ hub: newHub(), mediaDevices: devices, onFrame() {} });
  await capture.start();
  assert.deepEqual(devices.calls[0], {
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    video: false,
  });
  capture.stop();

  const rawDevices = fakeMediaDevices();
  const rawCapture = new MicCapture({ hub: newHub(), mediaDevices: rawDevices, raw: true, onFrame() {} });
  await rawCapture.start();
  assert.deepEqual(rawDevices.calls[0], {
    audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    video: false,
  });

  const denied = Object.assign(new Error("denied"), { name: "NotAllowedError" });
  const blocked = new MicCapture({
    hub: newHub(),
    mediaDevices: fakeMediaDevices({ error: denied }),
    onFrame() {},
  });
  await assert.rejects(blocked.start(), (error) => {
    assert.equal(error, denied);
    return true;
  });
});

test("the worklet loads once, frames reach onFrame and the graph ends in a silent output", async () => {
  const hub = newHub();
  const frames = [];
  const capture = new MicCapture({
    hub,
    mediaDevices: fakeMediaDevices(),
    onFrame: (pcm, rms) => frames.push([pcm, rms]),
  });
  const started = await capture.start();
  const ctx = hub.ensure();
  assert.deepEqual(started, { sampleRate: 48000 });
  assert.deepEqual(ctx.loadedModules, [WORKLET_URL]);

  const [node] = FakeAudioWorkletNode.instances;
  assert.equal(node.name, "pcm-16k");
  assert.deepEqual(node.options, { channelCount: 1, channelCountMode: "explicit" });
  const pcm = new Int16Array(1600).buffer;
  node.port.onmessage({ data: { pcm, rms: 0.25 } });
  assert.deepEqual(frames, [[pcm, 0.25]]);

  const source = ctx.nodes.find((n) => n.kind === "media-source");
  const gain = ctx.nodes.find((n) => n.kind === "gain");
  assert.equal(gain.gain.value, 0);
  assert.deepEqual(source.connections, [node]);
  assert.deepEqual(node.connections, [gain]);
  assert.deepEqual(gain.connections, [ctx.destination]);

  capture.stop();
  await capture.start();
  assert.deepEqual(ctx.loadedModules, [WORKLET_URL]);
});

test("a worklet that fails to load stops the microphone and surfaces a WorkletError", async () => {
  const hub = newHub();
  const devices = fakeMediaDevices({ trackCount: 2 });
  const cause = new Error("module blocked");
  hub.ensure().addModuleError = cause;
  const capture = new MicCapture({ hub, mediaDevices: devices, onFrame() {} });
  await assert.rejects(capture.start(), (error) => {
    assert.equal(error.name, "WorkletError");
    assert.equal(error.cause, cause);
    return true;
  });
  assert.deepEqual(
    devices.tracks.map((track) => track.stopped),
    [1, 1],
  );
});

test("stop releases every track and leaves the audio context open", async () => {
  const hub = newHub();
  const devices = fakeMediaDevices({ trackCount: 2 });
  const frames = [];
  const capture = new MicCapture({ hub, mediaDevices: devices, onFrame: (pcm) => frames.push(pcm) });
  await capture.start();
  const [node] = FakeAudioWorkletNode.instances;
  capture.stop();
  assert.deepEqual(
    devices.tracks.map((track) => track.stopped),
    [1, 1],
  );
  const ctx = hub.ensure();
  assert.equal(ctx.closeCalls, 0);
  assert.notEqual(ctx.state, "closed");
  assert.equal(node.port.onmessage, null);
  assert.equal(node.disconnected, true);
  capture.stop();
  assert.deepEqual(
    devices.tracks.map((track) => track.stopped),
    [1, 1],
  );
  assert.deepEqual(frames, []);
});
