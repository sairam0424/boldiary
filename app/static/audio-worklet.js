class Resampler {
  // windowed-sinc (Hann); any rate -> 16 kHz
  constructor(inRate, outRate = 16000, H = 24) {
    this.pass = inRate === outRate;
    this.H = H;
    this.ratio = inRate / outRate;
    this.fc = (0.45 * Math.min(inRate, outRate)) / inRate; // cycles per input sample
    this.buf = new Float32Array(1 << 15);
    this.len = H;
    this.t = H;
  }
  push(x, emit) {
    if (this.pass) {
      for (let i = 0; i < x.length; i++) emit(x[i]);
      return;
    }
    for (let o = 0; o < x.length; o += 4096)
      this._run(x.subarray(o, o + 4096), emit);
  }
  _run(x, emit) {
    const H = this.H,
      fc = this.fc;
    this.buf.set(x, this.len);
    this.len += x.length;
    while (this.t + H < this.len) {
      const n0 = Math.floor(this.t),
        fr = this.t - n0;
      let acc = 0,
        ws = 0;
      for (let k = 1 - H; k <= H; k++) {
        const d = k - fr,
          a = 2 * Math.PI * fc * d;
        const c =
          (d === 0 ? 1 : Math.sin(a) / a) *
          0.5 *
          (1 + Math.cos((Math.PI * d) / H));
        acc += this.buf[n0 + k] * c;
        ws += c; // ws makes DC gain exactly 1
      }
      emit(acc / ws);
      this.t += this.ratio;
    }
    const drop = Math.floor(this.t) - H; // keep H samples of history
    if (drop > 0) {
      this.buf.copyWithin(0, drop, this.len);
      this.len -= drop;
      this.t -= drop;
    }
  }
}
class Framer {
  constructor(cb, frameSamples = 1600) {
    this.cb = cb;
    this.n = frameSamples;
    this.i = 0;
    this.sum = 0;
    this.pcm = new Int16Array(frameSamples);
  }
  add(v) {
    if (!Number.isFinite(v)) v = 0;
    const c = Math.max(-1, Math.min(1, v));
    this.pcm[this.i++] = Math.round(c < 0 ? c * 32768 : c * 32767);
    this.sum += c * c;
    if (this.i === this.n) {
      const out = this.pcm,
        rms = Math.sqrt(this.sum / this.n);
      this.pcm = new Int16Array(this.n);
      this.i = 0;
      this.sum = 0;
      this.cb(out.buffer, rms);
    }
  }
}
if (typeof AudioWorkletProcessor !== "undefined") {
  class PcmProcessor extends AudioWorkletProcessor {
    constructor() {
      super();
      this.rs = new Resampler(sampleRate);
      this.fr = new Framer((b, rms) =>
        this.port.postMessage({ pcm: b, rms }, [b]),
      );
    }
    process(inputs) {
      const ch = inputs[0];
      if (ch && ch[0]) this.rs.push(ch[0], (v) => this.fr.add(v));
      return true; // false would let the node be collected
    }
  }
  registerProcessor("pcm-16k", PcmProcessor);
}
globalThis.BolAudio = { Resampler, Framer };
if (typeof module !== "undefined") module.exports = globalThis.BolAudio;
