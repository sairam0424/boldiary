// What the page tells her when a speech turn is lost, by what she was doing. A report has no record on
// screen yet, so the microphone is the way on. A confirm or a correct happens over a record that is
// still there, so the text points to the buttons under it instead of to the microphone.
import { WS_ERROR_KEY } from "./machine.js";

const FALLBACK_KEY = "ws.lost";
const BUTTONS_KEY = Object.freeze({
  "ws.lost": "ws.lost_buttons",
  "turn.stalled": "turn.stalled_buttons",
});

export function lostTurnKey(mode, code) {
  const key = WS_ERROR_KEY[code] || FALLBACK_KEY;
  if (mode === "report") return key;
  return BUTTONS_KEY[key] || key;
}
