// The send button of the BP panel is switched off, in looks and in what a press does, until both numbers can
// be sent (the panel's own check: numeric-fix.js). It carries aria-disabled and not `disabled`: it stays in the
// tab order, and a press on it is answered with the words about the number at fault instead of nothing. Pure
// of the page: the button, the check and the two things a press can do are handed in.

// The button follows the boxes: "true" while the check refuses them, "false" once it lets them through.
export function syncSendGate(send, spec, values) {
  const ready = spec.validate(values()).ok;
  send.setAttribute("aria-disabled", String(!ready));
  return ready;
}

// A press, or Enter in a box. Only numbers the check lets through are handed to `onSend`; for any other the
// message about the box at fault is said (`say` puts the mark and the focus on that box) and nothing is sent.
export function pressSend({ spec, values, onSend, say, t }) {
  const verdict = spec.validate(values);
  if (verdict.ok) onSend(values);
  else say(t(verdict.messageKey, verdict.params), verdict.field);
}
