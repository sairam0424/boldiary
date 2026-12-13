// The BP fix: what the two number boxes may hold and the text they become. Pure functions, no page.
//
// The text is the one the typed box sends ("BP 150/100"), so it goes through the same reply route and the
// server reads it like any typed change. The bounds are the ones that reader applies (app/domain/bp.py:
// upper 60 to 260, lower 30 to 160, upper greater than lower); tests/unit/test_numeric_fix_bounds.py reads
// both and fails if they drift apart.

// The id of a number box is this prefix and the field's name (the page's boxes and the Enter key agree on it).
export const BOX_ID_PREFIX = "numfix-";

export const SYS_MIN = 60;
export const SYS_MAX = 260;
export const DIA_MIN = 30;
export const DIA_MAX = 160;

const WHOLE_NUMBER = /^\d{1,3}$/;
const NOT_FILLED = "–";

export const composeBp = (sys, dia) => `BP ${sys}/${dia}`;

// A box holds a whole number of up to three digits, or it holds nothing usable.
export function wholeNumber(text) {
  const clean = String(text ?? "").trim();
  return WHOLE_NUMBER.test(clean) ? Number(clean) : null;
}

export const isBlank = (text) => String(text ?? "").trim() === "";

// The text that will be sent, as far as the boxes are filled: a dash stands for a box that is not.
export function previewBp({ sys, dia }) {
  const shown = (text) => {
    const number = wholeNumber(text);
    return number === null ? NOT_FILLED : String(number);
  };
  return composeBp(shown(sys), shown(dia));
}

const refused = (field, messageKey, params) =>
  params
    ? { ok: false, field, messageKey, params }
    : { ok: false, field, messageKey };

export const inside = (number, min, max) =>
  number !== null && number >= min && number <= max;

// Checked before anything is sent, so a number the server would refuse never leaves the page and the
// message names the box at fault. The text sent is made from the numbers, never from the raw box text.
export function validateBp({ sys, dia }) {
  if (isBlank(sys)) return refused("sys", "numfix.need_both");
  if (isBlank(dia)) return refused("dia", "numfix.need_both");
  const upper = wholeNumber(sys);
  const lower = wholeNumber(dia);
  if (!inside(upper, SYS_MIN, SYS_MAX))
    return refused("sys", "numfix.sys_range", { min: SYS_MIN, max: SYS_MAX });
  if (!inside(lower, DIA_MIN, DIA_MAX))
    return refused("dia", "numfix.dia_range", { min: DIA_MIN, max: DIA_MAX });
  if (upper <= lower) return refused("sys", "numfix.order");
  return { ok: true, sys: upper, dia: lower, text: composeBp(upper, lower) };
}

// The one field this panel mends: the row that carries its button, the words of the panel and its boxes.
export const BP_FIX = Object.freeze({
  rowKey: "bp",
  titleKey: "numfix.title",
  titleGlossKey: "numfix.title_gloss",
  fields: Object.freeze([
    Object.freeze({
      name: "sys",
      labelKey: "numfix.sys",
      glossKey: "numfix.sys_gloss",
      min: SYS_MIN,
      max: SYS_MAX,
    }),
    Object.freeze({
      name: "dia",
      labelKey: "numfix.dia",
      glossKey: "numfix.dia_gloss",
      min: DIA_MIN,
      max: DIA_MAX,
    }),
  ]),
  preview: previewBp,
  validate: validateBp,
});
