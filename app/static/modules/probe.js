// Can this page use a microphone at all, and what does a failed capture mean? Pure and DOM-free.
const BLOCKED = "mic-blocked";

export function probeMic(env) {
  const devices = env && env.mediaDevices;
  const usable =
    Boolean(env && env.isSecureContext) &&
    Boolean(devices) &&
    typeof devices.getUserMedia === "function";
  return usable
    ? { ok: true, reasonKey: null }
    : { ok: false, reasonKey: "mic.insecure" };
}

const ERROR_KEY = Object.freeze({
  NotAllowedError: "mic.denied",
  NotFoundError: "mic.no_device",
  NotReadableError: "mic.busy",
  AbortError: "mic.busy",
});

export function mapMicError(error) {
  const name = error && error.name;
  return { key: ERROR_KEY[name] || "mic.error", state: BLOCKED };
}
