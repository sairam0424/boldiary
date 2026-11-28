// The one line that tells her what to do now. It follows the state of the page and what is true of it
// right now (is a microphone turn open, is there anything to hear, is the engine ready), because the
// state name alone says things that are not so: a typed draft is not waiting for her voice.
import { STATE_TEXT_KEY } from "./machine.js";

const ENGINE_READY = "true";
const ENGINE_LOADING = "loading";

// engine is engineReadiness(): "true", "loading" or "false". turnMode is the open turn's mode or null.
// note names the text of an error that the page knows more about than "the engine did not start".
export function statusKey({
  state,
  note = null,
  turnMode = null,
  hasReadback = true,
  engine = ENGINE_READY,
}) {
  switch (state) {
    case "idle":
      if (engine === ENGINE_LOADING) return "status.loading";
      return engine === ENGINE_READY ? "status.ready" : "typed.stt_unavailable";
    case "awaiting-confirm":
      return turnMode === "confirm" ? "confirm.prompt" : "confirm.buttons";
    case "review":
      return hasReadback ? "readback.title" : "confirm.buttons";
    case "error":
      return note || STATE_TEXT_KEY.error;
    default:
      return STATE_TEXT_KEY[state];
  }
}
