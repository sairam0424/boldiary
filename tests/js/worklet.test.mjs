import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import vm from "node:vm";

const WORKLET_PATH = "../../app/static/audio-worklet.js";
const require = createRequire(import.meta.url);
const { Resampler, Framer } = require(WORKLET_PATH);
const SRC = readFileSync(new URL(WORKLET_PATH, import.meta.url), "utf8");

const IN_RMS = 0.5 / Math.SQRT2;
const BLOCK = 128;

function rms(values) {
  let sum = 0;
  for (const v of values) sum += v * v;
  return Math.sqrt(sum / values.length);
}

// Pushes one second of a 0.5-amplitude sine in 128-sample blocks and returns the output.
function run(rate, hz) {
  const resampler = new Resampler(rate);
  const out = [];
  for (let start = 0; start < rate; start += BLOCK) {
    const n = Math.min(BLOCK, rate - start);
    const block = new Float32Array(n);
    for (let i = 0; i < n; i++) block[i] = 0.5 * Math.sin((2 * Math.PI * hz * (start + i)) / rate);
    resampler.push(block, (v) => out.push(v));
  }
  return out;
}

test("1 kHz at 48000 Hz keeps its level through the resampler", () => {
  const ratio = rms(run(48000, 1000).slice(1600)) / IN_RMS;
  assert.ok(ratio > 0.99 && ratio < 1.01, `gain ${ratio}`);
});

test("1 kHz at 44100 Hz keeps its level through the resampler", () => {
  const ratio = rms(run(44100, 1000).slice(1600)) / IN_RMS;
  assert.ok(ratio > 0.99 && ratio < 1.01, `gain ${ratio}`);
});

test("10 kHz at 48000 Hz is filtered out before decimation", () => {
  const level = rms(run(48000, 10000).slice(1600));
  assert.ok(level < 0.002, `residual rms ${level}`);
});

test("a 16000 Hz input passes through unchanged", () => {
  const input = new Float32Array([0.1, 0.2, 0.3]);
  const out = [];
  new Resampler(16000).push(input, (v) => out.push(v));
  assert.deepEqual(out, Array.from(input));
});

test("one large push does not throw and emits all but the look-ahead", () => {
  const out = [];
  assert.doesNotThrow(() => new Resampler(48000).push(new Float32Array(48000), (v) => out.push(v)));
  assert.ok(out.length >= 15985 && out.length <= 16000, `emitted ${out.length}`);
});

test("Framer emits one 3200-byte frame and turns NaN into silence", () => {
  const frames = [];
  const framer = new Framer((pcm, level) => frames.push({ pcm, level }));
  for (let i = 0; i < 1599; i++) framer.add(0.5);
  assert.equal(frames.length, 0);
  framer.add(Number.NaN);
  assert.equal(frames.length, 1);
  assert.equal(frames[0].pcm.byteLength, 3200);
  const samples = new Int16Array(frames[0].pcm);
  assert.equal(samples[samples.length - 1], 0);
  assert.ok(Number.isFinite(frames[0].level));
  assert.ok(Math.abs(frames[0].level - 0.5) < 0.01, `rms ${frames[0].level}`);
});

test("the pcm-16k processor tolerates empty input and posts 3200-byte frames", () => {
  const posted = [];
  const registered = {};
  const sandbox = {
    AudioWorkletProcessor: class {
      constructor() {
        this.port = { postMessage: (message) => posted.push(message) };
      }
    },
    registerProcessor: (name, ctor) => {
      registered[name] = ctor;
    },
    sampleRate: 48000,
  };
  vm.runInNewContext(SRC, sandbox);
  const Processor = registered["pcm-16k"];
  assert.equal(typeof Processor, "function");
  const processor = new Processor();
  assert.equal(processor.process([]), true);
  assert.equal(processor.process([[]]), true);
  for (let i = 0; i < 375; i++) {
    const block = new Float32Array(BLOCK);
    for (let k = 0; k < BLOCK; k++) block[k] = 0.25 * Math.sin((2 * Math.PI * 440 * (i * BLOCK + k)) / 48000);
    assert.equal(processor.process([[block]]), true);
  }
  assert.equal(posted.length, 9);
  for (const message of posted) assert.equal(message.pcm.byteLength, 3200);
});
