// Doubles of browser APIs only. Nothing here replaces code under test.

export class FakeClock {
  constructor() {
    this.now = 0;
    this._next = 1;
    this._timers = new Map();
    this.setTimeout = (fn, ms = 0) => {
      const id = this._next++;
      this._timers.set(id, { fn, at: this.now + ms });
      return id;
    };
    this.clearTimeout = (id) => {
      this._timers.delete(id);
    };
  }

  get pending() {
    return this._timers.size;
  }

  // Runs every timer that is due within `ms`, earliest first, then moves the clock to the target.
  advance(ms) {
    const target = this.now + ms;
    for (;;) {
      let nextId = null;
      let nextAt = Infinity;
      for (const [id, timer] of this._timers) {
        if (timer.at <= target && timer.at < nextAt) {
          nextAt = timer.at;
          nextId = id;
        }
      }
      if (nextId === null) break;
      const timer = this._timers.get(nextId);
      this._timers.delete(nextId);
      this.now = timer.at;
      timer.fn();
    }
    this.now = target;
  }
}

function abortError() {
  return new DOMException("The operation was aborted.", "AbortError");
}

function makeResponse(spec) {
  const status = spec.status ?? 200;
  const hasBody = Object.hasOwn(spec, "json");
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() {
      if (!hasBody) throw new SyntaxError("Unexpected end of JSON input");
      return JSON.parse(JSON.stringify(spec.json));
    },
    async arrayBuffer() {
      if (!Object.hasOwn(spec, "bytes")) throw new TypeError("no bytes");
      return spec.bytes;
    },
  };
}

// routes: {"METHOD /path": {status?, json?, bytes?, hang?} | (call) => spec (may throw or be async)}
// The returned function records every request in `.calls` with the JSON body already parsed.
export function fakeFetch(routes) {
  const calls = [];
  const fetchImpl = (url, init = {}) => {
    const method = (init.method || "GET").toUpperCase();
    const rawBody = init.body;
    const call = {
      method,
      url,
      headers: init.headers || {},
      rawBody,
      body: rawBody === undefined ? undefined : JSON.parse(rawBody),
    };
    calls.push(call);
    const route = routes[`${method} ${url}`];
    if (route === undefined) {
      return Promise.reject(new Error(`fakeFetch: no route for ${method} ${url}`));
    }
    return new Promise((resolve, reject) => {
      const { signal } = init;
      if (signal) {
        if (signal.aborted) {
          reject(abortError());
          return;
        }
        signal.addEventListener("abort", () => reject(abortError()), { once: true });
      }
      Promise.resolve()
        .then(() => (typeof route === "function" ? route(call) : route))
        .then((spec) => {
          if (spec && spec.hang) return;
          resolve(makeResponse(spec));
        }, reject);
    });
  };
  fetchImpl.calls = calls;
  return fetchImpl;
}

// Resolves after every pending microtask and promise callback has run.
export const tick = () => new Promise((resolve) => setImmediate(resolve));

// ---- WebSocket ------------------------------------------------------------------------------

export class FakeSocket {
  static instances = [];

  static reset() {
    FakeSocket.instances = [];
  }

  constructor(url) {
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    this._listeners = {};
    FakeSocket.instances.push(this);
    queueMicrotask(() => {
      if (this.readyState !== 0) return;
      this.readyState = 1;
      this._dispatch("open", {});
    });
  }

  addEventListener(type, fn) {
    this._listeners[type] = [...(this._listeners[type] || []), fn];
  }

  removeEventListener(type, fn) {
    this._listeners[type] = (this._listeners[type] || []).filter((f) => f !== fn);
  }

  _dispatch(type, event) {
    for (const fn of this._listeners[type] || []) fn({ type, ...event });
  }

  send(data) {
    if (this.readyState !== 1) throw new Error("FakeSocket is not open");
    this.sent.push(data);
  }

  // Text messages the client sent, parsed. Binary frames are skipped.
  sentJson() {
    return this.sent.filter((m) => typeof m === "string").map((m) => JSON.parse(m));
  }

  close(code = 1000) {
    if (this.readyState >= 2) return;
    this.readyState = 2;
    queueMicrotask(() => {
      this.readyState = 3;
      this._dispatch("close", { code, wasClean: true });
    });
  }

  serverSend(message) {
    this._dispatch("message", { data: typeof message === "string" ? message : JSON.stringify(message) });
  }

  serverClose(code = 1000) {
    this.readyState = 3;
    this._dispatch("close", { code, wasClean: code === 1000 });
  }
}

// ---- Web Audio --------------------------------------------------------------------------------

class FakeGraphNode {
  constructor(kind) {
    this.kind = kind;
    this.connections = [];
    this.disconnected = false;
  }

  connect(target) {
    this.connections = [...this.connections, target];
    return target;
  }

  disconnect() {
    this.disconnected = true;
    this.connections = [];
  }
}

export class FakeAudioWorkletNode extends FakeGraphNode {
  static instances = [];

  static reset() {
    FakeAudioWorkletNode.instances = [];
  }

  constructor(context, name, options) {
    super("worklet");
    this.context = context;
    this.name = name;
    this.options = options;
    this.port = { onmessage: null };
    FakeAudioWorkletNode.instances.push(this);
  }
}

export class FakeBufferSource extends FakeGraphNode {
  constructor() {
    super("buffer-source");
    this.buffer = null;
    this.started = 0;
    this.stopped = 0;
    this.onended = null;
  }

  start() {
    this.started += 1;
  }

  stop() {
    this.stopped += 1;
  }
}

export class FakeAudioContext {
  static instances = [];

  static reset() {
    FakeAudioContext.instances = [];
    FakeAudioWorkletNode.reset();
  }

  constructor(options) {
    this.options = options;
    this.state = "suspended";
    this.sampleRate = 48000;
    this.destination = { kind: "destination" };
    this.resumeCalls = 0;
    this.closeCalls = 0;
    this.loadedModules = [];
    this.addModuleError = null;
    this.decodedDuration = 1.2;
    this.decodeError = null;
    this.sources = [];
    this.nodes = [];
    this.audioWorklet = {
      addModule: async (url) => {
        this.loadedModules = [...this.loadedModules, url];
        if (this.addModuleError) throw this.addModuleError;
      },
    };
    FakeAudioContext.instances.push(this);
  }

  async resume() {
    this.resumeCalls += 1;
    this.state = "running";
  }

  async close() {
    this.closeCalls += 1;
    this.state = "closed";
  }

  createMediaStreamSource(stream) {
    const node = new FakeGraphNode("media-source");
    node.stream = stream;
    this.nodes = [...this.nodes, node];
    return node;
  }

  createGain() {
    const node = new FakeGraphNode("gain");
    node.gain = { value: 1 };
    this.nodes = [...this.nodes, node];
    return node;
  }

  createBufferSource() {
    const source = new FakeBufferSource();
    this.sources = [...this.sources, source];
    return source;
  }

  async decodeAudioData(bytes) {
    if (this.decodeError) throw this.decodeError;
    return { duration: this.decodedDuration, bytes };
  }
}

export function fakeMediaDevices({ trackCount = 2, error = null } = {}) {
  const tracks = Array.from({ length: trackCount }, () => ({
    stopped: 0,
    stop() {
      this.stopped += 1;
    },
  }));
  const calls = [];
  return {
    calls,
    tracks,
    async getUserMedia(constraints) {
      calls.push(constraints);
      if (error) throw error;
      return { getTracks: () => tracks };
    },
  };
}

// ---- Speech synthesis -------------------------------------------------------------------------

export class FakeUtterance {
  constructor(text) {
    this.text = text;
    this.voice = null;
    this.lang = "";
    this.onend = null;
    this.onerror = null;
  }
}

export class FakeSpeech {
  constructor(voices = []) {
    this.voices = voices;
    this.utterances = [];
    this.cancelCalls = 0;
    this.touches = 0;
    this._listeners = {};
  }

  getVoices() {
    this.touches += 1;
    return this.voices;
  }

  speak(utterance) {
    this.touches += 1;
    this.utterances = [...this.utterances, utterance];
  }

  cancel() {
    this.touches += 1;
    this.cancelCalls += 1;
  }

  addEventListener(type, fn) {
    this._listeners[type] = [...(this._listeners[type] || []), fn];
  }

  removeEventListener(type, fn) {
    this._listeners[type] = (this._listeners[type] || []).filter((f) => f !== fn);
  }

  emit(type) {
    for (const fn of this._listeners[type] || []) fn({ type });
  }
}
