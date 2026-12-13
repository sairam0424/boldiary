// The send button of the BP panel is switched off, in looks and in what a press does, until both numbers can
// be sent (the panel's own check: numeric-fix.js). It carries aria-disabled and not `disabled`: it stays in the
// tab order, and a press on it is answered with the words about the number at fault instead of nothing. Pure
// of the page: the button, the check and the two things a press can do are handed in.
import { BOX_ID_PREFIX, inside, isBlank, wholeNumber } from "./numeric-fix.js";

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

// Enter in a box whose number is done (a whole number inside its own bounds) moves on to the next box that is
// still empty, and says nothing: the number cannot be wrong yet, and nothing is sent for half a report. The
// name of that box is returned. Otherwise null, and Enter does what it always did (a press). The last box
// has no next one, so Enter in it is unchanged.
export function boxAfterEnter(spec, values, fromName) {
  const at = spec.fields.findIndex((field) => field.name === fromName);
  if (at < 0) return null;
  const { min, max } = spec.fields[at];
  if (!inside(wholeNumber(values[fromName]), min, max)) return null;
  const next = spec.fields.slice(at + 1).find((field) => isBlank(values[field.name]));
  return next ? next.name : null;
}

// Enter in a box of the panel (`target` is the box): on to the next box when there is one to move to, and
// otherwise what it always was, a press.
export function enterInBox(spec, values, target, press) {
  const next = boxAfterEnter(spec, values, target.id.slice(BOX_ID_PREFIX.length));
  const box = next && target.ownerDocument.getElementById(BOX_ID_PREFIX + next);
  if (box) box.focus();
  else press();
}
