// Plays the spoken read-back: the server's clip when there is one, otherwise a LOCAL browser voice.
// A patient's read-back holds a name and values, so it is never handed to a network voice.
const AFTER_CLIP_MS = 1500;
const CLIP_WAIT_MS = 4000; // a clip still being made after this long is left behind: the browser voice speaks
const HINDI_LANG = /^hi/i;

export class TtsUnavailable extends Error {
  constructor(message) {
    super(message);
    this.name = "TtsUnavailable";
  }
}

export class Player {
  constructor({
    hub,
    fetchImpl = (...args) => fetch(...args),
    speech = globalThis.speechSynthesis,
    UtteranceImpl = globalThis.SpeechSynthesisUtterance,
    setTimeoutImpl = setTimeout,
    clearTimeoutImpl = clearTimeout,
    voiceWaitMs = 1000,
    clipWaitMs = CLIP_WAIT_MS,
  }) {
    this._hub = hub;
    this._fetch = fetchImpl;
    this._speech = speech;
    this._Utterance = UtteranceImpl;
    this._setTimeout = setTimeoutImpl;
    this._clearTimeout = clearTimeoutImpl;
    this._voiceWaitMs = voiceWaitMs;
    this._clipWaitMs = clipWaitMs;
    this._muted = false;
    this._current = null;
  }

  get muted() {
    return this._muted;
  }

  setMuted(muted) {
    this._muted = Boolean(muted);
    if (this._muted) this.stop();
  }

  stop() {
    const run = this._current;
    if (!run) return;
    run.halt();
    run.finish("stopped");
  }

  // Resolves "ended", "stopped", "timeout" or "muted"; rejects TtsUnavailable when no voice can speak.
  // The item holds the text and either the clip's url or `clip`, a promise of {url} that is awaited
  // here, at play time, so a stop that comes while the clip is still being made ends this run.
  play({ url, text, clip }) {
    if (this._muted) return Promise.resolve("muted");
    this.stop();
    const run = this._newRun();
    this._current = run;
    this._start(run, { url, text, clip }).catch((error) => {
      if (run.done) console.warn("read-back error after it was stopped", error);
      else run.fail(error);
    });
    return run.promise;
  }

  _newRun() {
    const run = { done: false, cleanups: [], halt: () => {} };
    run.promise = new Promise((resolve, reject) => {
      const settle = (fn, value) => {
        if (run.done) return;
        run.done = true;
        if (this._current === run) this._current = null;
        run.cleanups.forEach((cleanup) => cleanup());
        fn(value);
      };
      run.finish = (reason) => settle(resolve, reason);
      run.fail = (error) => settle(reject, error);
    });
    return run;
  }

  async _start(run, { url, text, clip }) {
    const clipUrl = clip ? await this._clipUrl(run, clip) : url;
    if (run.done) return;
    if (clipUrl && (await this._playClip(run, clipUrl))) return;
    if (run.done) return;
    await this._speak(run, text);
  }

  // The url of a clip that is still being made: null when it fails, has none, or is too late.
  _clipUrl(run, clip) {
    return new Promise((resolve) => {
      let timer = null;
      const done = (url) => {
        this._clearTimeout(timer);
        resolve(url);
      };
      timer = this._setTimeout(() => done(null), this._clipWaitMs);
      run.cleanups.push(() => done(null));
      Promise.resolve(clip).then(
        (spoken) => done((spoken && spoken.url) || null),
        () => done(null),
      );
    });
  }

  // true when the clip is playing (or the run was stopped while loading); false to fall back to a voice
  async _playClip(run, url) {
    const ctx = this._hub.ensure();
    let audio;
    try {
      const response = await this._fetch(url);
      if (!response.ok) return false;
      audio = await ctx.decodeAudioData(await response.arrayBuffer());
    } catch (error) {
      console.warn(
        "read-back clip unavailable, trying the browser voice",
        error,
      );
      return false;
    }
    if (run.done) return true;
    const source = ctx.createBufferSource();
    source.buffer = audio;
    source.connect(ctx.destination);
    const giveUpMs = Math.ceil(audio.duration * 1000) + AFTER_CLIP_MS;
    const timer = this._setTimeout(() => {
      source.stop();
      run.finish("timeout");
    }, giveUpMs);
    run.halt = () => source.stop();
    run.cleanups.push(() => {
      this._clearTimeout(timer);
      source.onended = null;
    });
    source.onended = () => run.finish("ended");
    source.start();
    return true;
  }

  async _speak(run, text) {
    const speech = this._speech;
    if (!speech || !this._Utterance)
      throw new TtsUnavailable("speech synthesis is not available");
    const voice = await this._localHindiVoice(run);
    if (run.done) return;
    if (!voice) throw new TtsUnavailable("no local Hindi voice");
    const utterance = new this._Utterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.onend = () => run.finish("ended");
    utterance.onerror = (event) => {
      const reason = event && event.error;
      if (reason === "canceled" || reason === "interrupted")
        run.finish("stopped");
      else run.fail(new TtsUnavailable(`speech failed: ${reason}`));
    };
    run.halt = () => speech.cancel();
    run.cleanups.push(() => {
      utterance.onend = null;
      utterance.onerror = null;
    });
    speech.cancel();
    speech.speak(utterance);
  }

  // Chrome fills the voice list late: wait for voiceschanged, but not longer than voiceWaitMs.
  _localHindiVoice(run) {
    const speech = this._speech;
    const pick = () =>
      speech.getVoices().find((v) => v.localService && HINDI_LANG.test(v.lang));
    if (speech.getVoices().length > 0) return Promise.resolve(pick());
    return new Promise((resolve) => {
      let timer = null;
      let settled = false;
      const done = (voice) => {
        if (settled) return;
        settled = true;
        this._clearTimeout(timer);
        speech.removeEventListener("voiceschanged", onChange);
        resolve(voice);
      };
      const onChange = () => {
        if (speech.getVoices().length > 0) done(pick());
      };
      timer = this._setTimeout(() => done(undefined), this._voiceWaitMs);
      speech.addEventListener("voiceschanged", onChange);
      run.cleanups.push(() => done(undefined));
    });
  }
}
