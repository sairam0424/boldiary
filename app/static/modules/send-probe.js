// The About sheet's live test: try to send ONE request to an address that cannot exist, and see whether the
// browser's own policy refuses it. A refused request raises `securitypolicyviolation` on the document; that
// event is the whole evidence, if it names this request. It proves what this page's policy did to this one test request, nothing more.
// Pure and injectable: the document, the fetch and the timer come in, so nothing here runs at import time.
// This is the only place in the page that names the address, written in full on purpose (a test pins that).
export const PROBE_URL = "https://offline-check.invalid/";
export const PROBE_TIMEOUT_MS = 800;
const VIOLATION = "securitypolicyviolation";
const PROBE_OPTIONS = {
  mode: "no-cors",
  credentials: "omit",
  referrerPolicy: "no-referrer",
  cache: "no-store",
};

// One event counts only if it is this probe's own refusal: a connect-src violation that names the probe host
// and comes from an enforced policy. An injected style, a stray image or a Report-Only policy is ignored.
function isProbeRefusal(event) {
  return (
    String(event.effectiveDirective || "").startsWith("connect-src") &&
    String(event.blockedURI || "").includes(new URL(PROBE_URL).host) &&
    event.disposition !== "report"
  );
}

// Resolves to { blocked: true, directive } when the policy event fired within `timeoutMs`, else { blocked: false }.
// It never throws and leaves no rejection unhandled: the request is expected to fail, the event is the answer.
export function probeSend({
  doc,
  fetchImpl,
  setTimer,
  clearTimer,
  timeoutMs = PROBE_TIMEOUT_MS,
}) {
  return new Promise((resolve) => {
    let timer = null;
    let settled = false;
    const finish = (verdict) => {
      if (settled) return;
      settled = true;
      doc.removeEventListener(VIOLATION, onViolation);
      clearTimer(timer);
      resolve(verdict);
    };
    function onViolation(event) {
      if (!isProbeRefusal(event)) return;
      finish({ blocked: true, directive: event.effectiveDirective });
    }
    doc.addEventListener(VIOLATION, onViolation);
    timer = setTimer(() => finish({ blocked: false }), timeoutMs);
    try {
      Promise.resolve(fetchImpl(PROBE_URL, { ...PROBE_OPTIONS })).catch(
        () => {},
      );
    } catch {
      // A call that fails before it starts is the same as a request that fails: only the event counts.
    }
  });
}
