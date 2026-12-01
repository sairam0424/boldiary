// What the typed box and its button are for right now. With no draft they start a new report; with a
// draft the same box is the way to type a change, so it says so. Off while a request is in flight, so a
// double press makes one draft and sends one reply.
export function typedBoxView({ hasDraft, busy }) {
  return hasDraft
    ? {
        labelKey: "typed.label_change",
        labelGlossKey: "typed.label_change_gloss",
        submitKey: "typed.submit_change",
        submitGlossKey: "typed.submit_change_gloss",
        placeholderKey: "typed.placeholder_change_bp",
        disabled: busy,
      }
    : {
        labelKey: "typed.label",
        labelGlossKey: "typed.label_gloss",
        submitKey: "typed.submit",
        submitGlossKey: "typed.submit_gloss",
        placeholderKey: null,
        disabled: busy,
      };
}
