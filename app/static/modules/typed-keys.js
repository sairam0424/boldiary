// Which key press sends the typed box. Plain Enter does; Shift+Enter and Alt+Enter stay a new line. The
// Enter that commits a Hindi composition must not send: browsers say so with isComposing, and Safari and
// Gboard send it with keyCode 229 and isComposing already false. A held-down key sends once: its first press
// sends (isSendKey) and the repeats that follow are only taken, so no new lines pile up (isHeldEnter).
const COMPOSITION_KEY_CODE = 229;

const isPlainEnter = (event) =>
  event.key === "Enter" &&
  !event.shiftKey &&
  !event.altKey &&
  !event.isComposing &&
  event.keyCode !== COMPOSITION_KEY_CODE;

export const isSendKey = (event) => isPlainEnter(event) && !event.repeat;

export const isHeldEnter = (event) => isPlainEnter(event) && event.repeat === true;
