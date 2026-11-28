export const STATES = Object.freeze({
  BOOTING: "booting",
  IDLE: "idle",
  LISTENING: "listening",
  THINKING: "thinking",
  REVIEW: "review",
  READBACK: "readback",
  AWAITING_CONFIRM: "awaiting-confirm",
  CORRECTING: "correcting",
  RECONNECTING: "reconnecting",
  SAVED: "saved",
  ERROR: "error",
  MIC_BLOCKED: "mic-blocked",
  NO_SPEECH: "no-speech",
});
export const STATE_NAMES = Object.freeze(Object.values(STATES)); // "reconnecting" is reserved (C3); nothing sets it

export function setState(name, doc = document) {
  if (!STATE_NAMES.includes(name))
    throw new RangeError(`unknown state: ${name}`);
  doc.getElementById("status").dataset.state = name;
  doc.body.dataset.state = name;
  return name;
}
export const STATE_TEXT_KEY = Object.freeze({
  booting: "status.loading",
  idle: "status.ready",
  listening: "mic.listening",
  thinking: "proc.working",
  review: "readback.title",
  readback: "readback.title",
  "awaiting-confirm": "confirm.prompt",
  correcting: "correct.hint",
  reconnecting: "status.loading",
  saved: "save.done",
  error: "status.error",
  "mic-blocked": "mic.blocked",
  "no-speech": "mic.no_speech",
});
export const WS_ERROR_KEY = Object.freeze({
  busy: "ws.busy",
  stt_unavailable: "typed.stt_unavailable",
  bad_frame: "ws.lost",
  idle: "ws.lost",
  // the page's own: a turn_end that the server never sent
  stalled: "turn.stalled",
});
