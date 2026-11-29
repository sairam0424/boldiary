// N-best front end (contract A1): the speech engine's other hearings of a turn ride along with the
// draft and reply calls, so a danger sign heard only in a lesser hypothesis can still be flagged. The
// server never asks for them and never needs them; a turn without them is the turn as it always was.
export const MAX_ALTERNATIVES = 4;
export const MAX_ALTERNATIVE_CHARS = 2000;

const NONE = Object.freeze([]);

// Cut by code points, which is how the server counts, so no half of a surrogate pair is sent.
const cutToLimit = (text) =>
  text.length <= MAX_ALTERNATIVE_CHARS
    ? text
    : Array.from(text).slice(0, MAX_ALTERNATIVE_CHARS).join("");

// Any value in, a frozen list of 0 to 4 usable hypotheses out. Never throws: a field that is missing or
// malformed is no alternatives.
export function cleanAlternatives(raw) {
  if (!Array.isArray(raw)) return NONE;
  const kept = [];
  for (const item of raw) {
    if (kept.length >= MAX_ALTERNATIVES) break;
    if (typeof item !== "string") continue;
    const text = item.trim();
    if (text) kept.push(cutToLimit(text));
  }
  return kept.length ? Object.freeze(kept) : NONE;
}

// What a turn_end hands to the draft or reply call of its own turn. A recorded sample clip passes none.
export const turnAlternatives = (event, sample) =>
  sample ? NONE : cleanAlternatives(event && event.alts);
