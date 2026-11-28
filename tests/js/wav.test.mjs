import assert from "node:assert/strict";
import { test } from "node:test";
import {
  ClipFeeder,
  WavError,
  parseWav,
  toFrames,
} from "../../app/static/modules/wav.js";
import { FakeClock } from "./support/fakes.mjs";

const HEADER_BYTES = 44;

function wav(
  samples,
  { rate = 16000, channels = 1, bits = 16, dataAt = 36 } = {},
) {
  const buf = new ArrayBuffer(HEADER_BYTES + samples.length * 2);
  const view = new DataView(buf);
  const ascii = (offset, text) =>
    [...text].forEach((ch, i) => view.setUint8(offset + i, ch.charCodeAt(0)));
  ascii(0, "RIFF");
  view.setUint32(4, buf.byteLength - 8, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, channels, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * channels * (bits / 8), true);
  view.setUint16(32, channels * (bits / 8), true);
  view.setUint16(34, bits, true);
  ascii(dataAt, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(HEADER_BYTES + i * 2, s, true));
  return buf;
}

test("a 16 kHz mono PCM16 buffer parses to the same samples", () => {
  const samples = [0, 1, -1, 32767, -32768, 1234];
  const parsed = parseWav(wav(samples));
  assert.ok(parsed instanceof Int16Array);
  assert.deepEqual([...parsed], samples);
});

test("a buffer that is not RIFF/WAVE is rejected as not_riff", () => {
  const junk = new Uint8Array(64).fill(7).buffer;
  assert.throws(
    () => parseWav(junk),
    (error) => error instanceof WavError && error.code === "not_riff",
  );
  assert.throws(
    () => parseWav(new ArrayBuffer(10)),
    (error) => error instanceof WavError && error.code === "not_riff",
  );
});

test("another rate, channel count, bit depth or data offset is unsupported", () => {
  const cases = [
    wav([1, 2], { rate: 8000 }),
    wav([1, 2], { channels: 2 }),
    wav([1, 2], { bits: 8 }),
    wav([1, 2], { dataAt: 38 }),
  ];
  for (const buf of cases) {
    assert.throws(
      () => parseWav(buf),
      (error) => error instanceof WavError && error.code === "unsupported",
    );
  }
});

test("toFrames makes 3200-byte frames and appends 2 s of zero padding", () => {
  const frames = toFrames(new Int16Array(16000).fill(5));
  assert.equal(frames.length, 10 + 20);
  for (const frame of frames) assert.equal(frame.byteLength, 3200);
  assert.ok(new Int16Array(frames[9]).every((s) => s === 5));
  assert.ok(new Int16Array(frames[10]).every((s) => s === 0));
  assert.equal(toFrames(new Int16Array(100), 0).length, 1);
});

test("ClipFeeder sends one frame per pace tick", () => {
  const clock = new FakeClock();
  const sent = [];
  const feeder = new ClipFeeder({
    sendFrame: (frame) => sent.push(frame) > 0,
    setTimeoutImpl: clock.setTimeout,
    paceMs: 100,
  });
  const frames = [1, 2, 3, 4].map((n) => new Int16Array(1600).fill(n).buffer);
  feeder.feed(frames);
  assert.equal(sent.length, 1);
  clock.advance(100);
  assert.equal(sent.length, 2);
  clock.advance(100);
  assert.equal(sent.length, 3);
  feeder.abort();
  clock.advance(1000);
  assert.equal(sent.length, 3);
});

test("ClipFeeder retries the same frame while sendFrame refuses and drops none", async () => {
  const clock = new FakeClock();
  const sent = [];
  let accept = false;
  const feeder = new ClipFeeder({
    sendFrame: (frame) => {
      if (!accept) return false;
      sent.push(new Int16Array(frame)[0]);
      return true;
    },
    setTimeoutImpl: clock.setTimeout,
    paceMs: 100,
  });
  const frames = [1, 2, 3].map((n) => new Int16Array(1600).fill(n).buffer);
  const done = feeder.feed(frames);
  clock.advance(300);
  assert.deepEqual(sent, []);
  accept = true;
  clock.advance(100);
  clock.advance(100);
  clock.advance(100);
  assert.deepEqual(sent, [1, 2, 3]);
  await done;
  const instant = [];
  await new ClipFeeder({
    sendFrame: (frame) => instant.push(frame) > 0,
    paceMs: 0,
  }).feed(frames);
  assert.equal(instant.length, 3);
});
