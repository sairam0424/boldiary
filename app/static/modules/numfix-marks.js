// What a number box of the BP panel tells a screen reader. Every box is described by its printed range
// ("<id>-range", set when the box is made); the box at fault is described by the range and then the error
// line, so a person who lands on it hears both. Taking the error down takes the mark and the link down and
// keeps the range. The page's own pieces are handed in, so this holds no id of its own but the range suffix.
const RANGE_SUFFIX = "-range";

export function clearBoxMarks(panel) {
  for (const input of panel.querySelectorAll("input")) {
    input.removeAttribute("aria-invalid");
    input.setAttribute("aria-describedby", input.id + RANGE_SUFFIX);
  }
}

export function markBoxAtFault(input, messageId) {
  input.setAttribute("aria-invalid", "true");
  input.setAttribute("aria-describedby", `${input.id}${RANGE_SUFFIX} ${messageId}`);
}
