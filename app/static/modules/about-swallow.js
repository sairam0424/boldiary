// The tail of a double tap on a button that closes the About sheet. closeSheet runs inside the first click, so the
// second click of the double tap lands on whatever is under the pointer once the modal is gone (the microphone,
// the sample tile, a household card). For a short while ONE capture-phase `click` listener on the document eats
// such clicks. The document, the clock and the timer are handed in, and nothing runs at import time.
import { clock } from "./about-pointer.js";

export const SWALLOW_MS = 500;
const armed = new WeakSet(); // the documents that hold the listener at this moment

// Stops and cancels every click of a series (event.detail > 1) and every click within `ms` of the call. It lets
// go of itself on the timer, or at the first click after `ms` (a series that runs on is eaten one last time).
// Called while it is armed, it does nothing: one listener and one timer per document.
export function swallowDoubleClicks(doc, ms = SWALLOW_MS, now = clock, setTimer = setTimeout, clearTimer = clearTimeout) {
  if (armed.has(doc)) return;
  const since = now();
  let timer;
  const release = () => {
    doc.removeEventListener("click", onClick, true);
    clearTimer(timer);
    armed.delete(doc);
  };
  function onClick(event) {
    const late = now() - since >= ms;
    if (late) release();
    if (late && !(event.detail > 1)) return;
    event.stopPropagation();
    event.preventDefault();
  }
  doc.addEventListener("click", onClick, true);
  timer = setTimer(release, ms);
  armed.add(doc);
}
