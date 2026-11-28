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
