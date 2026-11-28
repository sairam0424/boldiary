// Microphone capture and the shared audio context. Audio never leaves the browser except as the
// 16 kHz frames sent to our own /ws/stt, and nothing here writes it anywhere.
const WORKLET_URL = "/static/audio-worklet.js";
const WORKLET_NAME = "pcm-16k";

// One module load per context: a retry after a failure must be able to try again.
const workletLoads = new WeakMap();

function loadWorklet(ctx) {
  const known = workletLoads.get(ctx);
  if (known) return known;
  const loading = ctx.audioWorklet.addModule(WORKLET_URL).catch((error) => {
    workletLoads.delete(ctx);
    throw error;
  });
  workletLoads.set(ctx, loading);
  return loading;
}

function workletError(cause) {
  const error = new Error(
    `audio worklet failed to load: ${cause && cause.message ? cause.message : cause}`,
    { cause },
  );
  error.name = "WorkletError";
  return error;
}

function stoppedWhileStarting() {
  const error = new Error("the microphone was stopped before it began");
  error.name = "AbortError";
  return error;
}

export class AudioHub {
  constructor({
    AudioContextImpl = globalThis.AudioContext ?? globalThis.webkitAudioContext,
  } = {}) {
    this._AudioContextImpl = AudioContextImpl;
    this._ctx = null;
  }

  // Call it first in every click handler: a context only starts inside a user gesture.
  ensure() {
    if (!this._ctx)
      this._ctx = new this._AudioContextImpl({ latencyHint: "interactive" });
    if (this._ctx.state !== "running") {
      const resumed = this._ctx.resume();
      if (resumed && typeof resumed.catch === "function") {
        resumed.catch((error) =>
          console.warn("audio context could not resume", error),
        );
      }
    }
    return this._ctx;
  }
}

export class MicCapture {
  constructor({
    hub,
    mediaDevices = globalThis.navigator?.mediaDevices,
    raw = false,
    onFrame,
  }) {
    this._hub = hub;
    this._mediaDevices = mediaDevices;
    this._raw = raw;
    this._onFrame = onFrame;
    this._stream = null;
    this._nodes = [];
    this._port = null;
    this._generation = 0; // stop() moves it on: a start() that is still waiting must give up
  }

  async start() {
    this.stop();
    const generation = this._generation;
    const ctx = this._hub.ensure(); // before any await, so the gesture is still valid
    const processing = !this._raw;
    // No sampleRate constraint: the worklet resamples whatever rate the device gives.
    const stream = await this._mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: processing,
        noiseSuppression: processing,
        autoGainControl: processing,
      },
      video: false,
    });
    const release = () => stream.getTracks().forEach((track) => track.stop());
    if (generation !== this._generation) {
      release(); // stopped while the permission prompt was open: the microphone must not go live
      throw stoppedWhileStarting();
    }
    try {
      await loadWorklet(ctx);
    } catch (cause) {
      release();
      throw workletError(cause);
    }
    if (generation !== this._generation) {
      release();
      throw stoppedWhileStarting();
    }
    const source = ctx.createMediaStreamSource(stream);
    const node = new globalThis.AudioWorkletNode(ctx, WORKLET_NAME, {
      channelCount: 1,
      channelCountMode: "explicit",
    });
    const silent = ctx.createGain(); // keeps the node pulled by the graph without playing the mic
    silent.gain.value = 0;
    node.port.onmessage = (event) =>
      this._onFrame(event.data.pcm, event.data.rms);
    source.connect(node);
    node.connect(silent);
    silent.connect(ctx.destination);
    this._stream = stream;
    this._nodes = [source, node, silent];
    this._port = node.port;
    return { sampleRate: ctx.sampleRate };
  }

  stop() {
    this._generation += 1;
    if (this._port) this._port.onmessage = null;
    this._nodes.forEach((node) => node.disconnect());
    if (this._stream) this._stream.getTracks().forEach((track) => track.stop());
    this._stream = null;
    this._nodes = [];
    this._port = null;
  }
}
