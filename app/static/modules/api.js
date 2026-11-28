// C4: stateless server; the browser holds the draft
export const ENDPOINTS = Object.freeze({
  status: "/api/status",
  beneficiaries: "/api/beneficiaries",
  extract: "/api/extract",
  reply: "/api/reply",
  visits: "/api/visits",
  tts: "/api/tts",
  fixtures: "/api/fixtures",
  ws: "/ws/stt",
});
export class ApiError extends Error {
  constructor(status, code, fields = []) {
    super(`${code} (${status})`);
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}
const MAX_WORDS = 200;
const toWordConf = (words) =>
  Array.isArray(words) && words.length
    ? words.slice(0, MAX_WORDS).map(({ w, c }) => ({ w, c }))
    : undefined;

export function createApi({
  fetchImpl = (...a) => fetch(...a),
  timeoutMs = 10000,
  setTimeoutImpl = setTimeout,
  clearTimeoutImpl = clearTimeout,
} = {}) {
  async function call(method, path, body) {
    const ctl = new AbortController();
    const timer = setTimeoutImpl(() => ctl.abort(), timeoutMs);
    let res;
    try {
      res = await fetchImpl(path, {
        method,
        signal: ctl.signal,
        headers:
          body === undefined ? {} : { "content-type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new ApiError(0, ctl.signal.aborted ? "timeout" : "network");
    } finally {
      clearTimeoutImpl(timer);
    }
    const json = await res.json().catch(() => null);
    if (!res.ok) {
      const err = (json && json.error) || {};
      throw new ApiError(
        res.status,
        err.code || "http_error",
        err.fields || [],
      );
    }
    return json;
  }
  const post = (path, body) => call("POST", path, body);
  async function tts(text) {
    if (!text) return null;
    try {
      return await post(ENDPOINTS.tts, { text });
    } catch (e) {
      if (e instanceof ApiError) return null;
      throw e;
    } // read-back falls back to browser voice, then text
  }
  const spoken = async (text) => {
    const r = await tts(text);
    return { text, url: r ? r.url : null };
  };
  return Object.freeze({
    status: () => call("GET", ENDPOINTS.status),
    visits: () => call("GET", ENDPOINTS.visits),
    fixtures: () => call("GET", ENDPOINTS.fixtures),
    async households() {
      const rows = await call("GET", ENDPOINTS.beneficiaries);
      return rows.filter(
        (r) => r.is_demo && r.due_days !== null && r.due_days !== undefined,
      );
    },
    async draft({ text, beneficiaryId, visitType, wordConf }) {
      const body = { text };
      if (beneficiaryId) body.beneficiary_id = beneficiaryId;
      if (visitType) body.visit_type = visitType;
      const wc = toWordConf(wordConf);
      if (wc) body.word_conf = wc;
      const r = await post(ENDPOINTS.extract, body);
      return {
        record: r.record,
        red: r.red,
        missing: r.missing,
        readback: await spoken(r.readback_hi),
      };
    },
    async reply({ text, record, state, wordConf }) {
      // voice reply and typed edit use the same route
      const body = { text, record, state }; // state is the C3 data-state name, verbatim (C4)
      const wc = toWordConf(wordConf);
      if (wc) body.word_conf = wc;
      const r = await post(ENDPOINTS.reply, body);
      return { ...r, speak: r.speak_text ? await spoken(r.speak_text) : null };
    },
    confirm: ({ record, via, corrections }) =>
      post(ENDPOINTS.visits, {
        record,
        confirmed_via: via,
        corrections: Math.max(0, Math.min(3, corrections | 0)),
      }),
    cancel: () => ({ ok: true }), // client side only: the server holds no draft
    tts,
  });
}
