import assert from "node:assert/strict";
import { after, before, beforeEach, test } from "node:test";
import { AudioHub, MicCapture } from "../../app/static/modules/mic.js";
import {
  FakeAudioContext,
  FakeAudioWorkletNode,
  fakeMediaDevices,
  tick,
} from "./support/fakes.mjs";

before(() => {
  globalThis.AudioWorkletNode = FakeAudioWorkletNode;
});
after(() => {
  delete globalThis.AudioWorkletNode;
});
beforeEach(() => FakeAudioContext.reset());

const newHub = () => new AudioHub({ AudioContextImpl: FakeAudioContext });

// getUserMedia that answers only when the test lets it, like a browser permission prompt.
function slowDevices() {
  const devices = fakeMediaDevices({ trackCount: 2 });
  let allow = () => {};
  const asked = new Promise((resolve) => {
    allow = resolve;
  });
  return {
    devices,
    allow,
    mediaDevices: {
      getUserMedia: async (constraints) => {
        await asked;
        return devices.getUserMedia(constraints);
      },
    },
  };
}

const isAbort = (error) => {
  assert.equal(error.name, "AbortError");
  return true;
};

test("a stop while the permission prompt is open releases the microphone when it is granted", async () => {
  const slow = slowDevices();
  const frames = [];
  const capture = new MicCapture({
    hub: newHub(),
    mediaDevices: slow.mediaDevices,
    onFrame: (pcm) => frames.push(pcm),
  });
  const starting = assert.rejects(capture.start(), isAbort);
  await tick();
  capture.stop();
  assert.deepEqual(slow.devices.tracks.map((t) => t.stopped), [0, 0]);
  slow.allow();
  await starting;
  assert.deepEqual(slow.devices.tracks.map((t) => t.stopped), [1, 1]);
  assert.equal(FakeAudioWorkletNode.instances.length, 0);
  assert.deepEqual(frames, []);
});

test("a stop while the worklet loads releases the microphone and builds no graph", async () => {
  const hub = newHub();
  const devices = fakeMediaDevices({ trackCount: 2 });
  const ctx = hub.ensure();
  let loaded = () => {};
  ctx.audioWorklet.addModule = () =>
    new Promise((resolve) => {
      loaded = resolve;
    });
  const capture = new MicCapture({ hub, mediaDevices: devices, onFrame() {} });
  const starting = assert.rejects(capture.start(), isAbort);
  await tick();
  capture.stop();
  loaded();
  await starting;
  assert.deepEqual(devices.tracks.map((t) => t.stopped), [1, 1]);
  assert.equal(FakeAudioWorkletNode.instances.length, 0);
  assert.equal(ctx.nodes.length, 0);
});

test("a capture that was stopped while starting can be started again", async () => {
  const slow = slowDevices();
  const hub = newHub();
  const capture = new MicCapture({ hub, mediaDevices: slow.mediaDevices, onFrame() {} });
  const first = assert.rejects(capture.start(), isAbort);
  await tick();
  capture.stop();
  slow.allow();
  await first;

  const devices = fakeMediaDevices({ trackCount: 1 });
  const again = new MicCapture({ hub, mediaDevices: devices, onFrame() {} });
  await again.start();
  assert.equal(FakeAudioWorkletNode.instances.length, 1);
  assert.deepEqual(devices.tracks.map((t) => t.stopped), [0]);
  again.stop();
  assert.deepEqual(devices.tracks.map((t) => t.stopped), [1]);
});

test("a stop before start is still harmless and start works afterwards", async () => {
  const devices = fakeMediaDevices({ trackCount: 1 });
  const capture = new MicCapture({ hub: newHub(), mediaDevices: devices, onFrame() {} });
  capture.stop();
  await capture.start();
  assert.equal(FakeAudioWorkletNode.instances.length, 1);
  assert.deepEqual(devices.tracks.map((t) => t.stopped), [0]);
});
