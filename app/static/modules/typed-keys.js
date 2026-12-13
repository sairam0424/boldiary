// Which key press sends the typed box. Plain Enter does; Shift+Enter and Alt+Enter stay a new line. The
// Enter that commits a Hindi composition must not send: browsers say so with isComposing, and Safari and
// Gboard send it with keyCode 229 and isComposing already false. A held-down key sends once.
const COMPOSITION_KEY_CODE = 229;

export function isSendKey(event) {
  return (
    event.key === "Enter" &&
    !event.shiftKey &&
    !event.altKey &&
    !event.isComposing &&
    event.keyCode !== COMPOSITION_KEY_CODE &&
    !event.repeat
  );
}
