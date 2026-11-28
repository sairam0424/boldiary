// Sample clips: parse a 16 kHz mono PCM16 WAV and feed it to the speech socket like a microphone would.
// Nothing here touches the DOM, the network or the audio device.
const HEADER_BYTES = 44;
const FORMAT_PCM = 1;
const RATE_HZ = 16000;
const FRAME_SAMPLES = 1600;
const FRAME_MS = 100;
const DEFAULT_PAD_MS = 2000;

export class WavError extends Error {
  constructor(code, message) {
    super(message || code);
    this.name = "WavError";
    this.code = code;
  }
}

const tag = (view, offset) =>
  String.fromCharCode(
    ...[0, 1, 2, 3].map((i) => view.getUint8(offset + i)),
  );

export function parseWav(buf) {
  if (buf.byteLength < HEADER_BYTES)
    throw new WavError("not_riff", "too short to be a WAV file");
  const view = new DataView(buf);
  if (tag(view, 0) !== "RIFF" || tag(view, 8) !== "WAVE")
    throw new WavError("not_riff", "not a RIFF/WAVE file");
  const supported =
    tag(view, 12) === "fmt " &&
    view.getUint16(20, true) === FORMAT_PCM &&
    view.getUint16(22, true) === 1 &&
    view.getUint32(24, true) === RATE_HZ &&
    view.getUint16(34, true) === 16 &&
    tag(view, 36) === "data";
  if (!supported)
    throw new WavError("unsupported", "only 16 kHz mono 16-bit PCM is accepted");
  const declared = view.getUint32(40, true);
  const available = buf.byteLength - HEADER_BYTES;
  const bytes = Math.min(declared, available) & ~1;
  return new Int16Array(buf.slice(HEADER_BYTES, HEADER_BYTES + bytes));
}

// Whole 1600-sample frames: the last audio frame is zero-filled, then padMs of silence follows so the
// server's endpointing sees the speaker stop.
export function toFrames(samples, padMs = DEFAULT_PAD_MS) {
  const audioFrames = Math.ceil(samples.length / FRAME_SAMPLES);
  const padFrames = Math.ceil(padMs / FRAME_MS);
  const frames = [];
  for (let index = 0; index < audioFrames + padFrames; index += 1) {
    const frame = new Int16Array(FRAME_SAMPLES);
    if (index < audioFrames)
      frame.set(samples.subarray(index * FRAME_SAMPLES, (index + 1) * FRAME_SAMPLES));
    frames.push(frame.buffer);
  }
  return frames;
}

// Never drops a frame: while sendFrame says no, the same frame is offered again on the next tick.
export class ClipFeeder {
  constructor({
    sendFrame,
    setTimeoutImpl = (...args) => setTimeout(...args), // not bare: a method call on `this` is illegal for the native one
    clearTimeoutImpl = (...args) => clearTimeout(...args),
    paceMs = FRAME_MS,
  }) {
    this._sendFrame = sendFrame;
    this._setTimeout = setTimeoutImpl;
    this._clearTimeout = clearTimeoutImpl;
    this._paceMs = paceMs;
    this._aborted = false;
    this._timer = null;
    this._finish = null;
  }

  feed(frames) {
    return new Promise((resolve) => {
      let next = 0;
      this._finish = resolve;
      const tick = () => {
        this._timer = null;
        if (this._aborted) return;
        while (next < frames.length && this._sendFrame(frames[next])) {
          next += 1;
          if (this._paceMs > 0) break;
        }
        if (next >= frames.length) {
          resolve();
          return;
        }
        this._timer = this._setTimeout(tick, this._paceMs);
      };
      tick();
    });
  }

  abort() {
    this._aborted = true;
    if (this._timer !== null) this._clearTimeout(this._timer);
    this._timer = null;
    if (this._finish) this._finish();
  }
}
