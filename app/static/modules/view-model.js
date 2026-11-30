// Pure functions from the visit record and the audio level to what the page shows. No DOM here.

export const ROW_ORDER = Object.freeze([
  "beneficiary",
  "visit_type",
  "visit_date",
  "bp",
  "weight_kg",
  "temperature",
  "hb_g_dl",
  "symptoms",
  "danger_signs",
  "ifa_given",
  "referral_to",
  "follow_up_date",
]);

const MAX_LEVELS = 48;
const REQUIRED_KEYS = new Set(["beneficiary", "visit_type"]);
// A value that was heard but is doubtful says so in words as well as in colour (WCAG 1.4.1).
const UNSURE_VALUE_KEY = "field.unsure_value";
const unsureMarker = (isDoubtful) =>
  isDoubtful ? { markerKey: UNSURE_VALUE_KEY } : {};
const DAY_MS = 86400000;
const WEEKDAYS = Object.freeze(["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"]);
const MONTHS = Object.freeze([
  "जन",
  "फ़र",
  "मार्च",
  "अप्रै",
  "मई",
  "जून",
  "जुला",
  "अग",
  "सित",
  "अक्टू",
  "नव",
  "दिसं",
]);
const RELATIVE_DAY = Object.freeze(["आज", "कल", "परसों"]);

// Dates are parsed at UTC noon so a time zone shift can never move the calendar day.
const parseDay = (iso) => new Date(`${iso}T12:00:00Z`);

export function formatDate(iso, todayIso) {
  const date = parseDay(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const plain = `${WEEKDAYS[date.getUTCDay()]} ${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`;
  const diff = Math.round(
    (date.getTime() - parseDay(todayIso).getTime()) / DAY_MS,
  );
  return diff >= 0 && diff < RELATIVE_DAY.length
    ? `${RELATIVE_DAY[diff]} (${plain})`
    : plain;
}

const SAVED_TIME = /^\d{4}-\d{2}-\d{2}T(\d{2}:\d{2})/;

// What one saved visit shows, from what the server already returns for it. `created_at` is written in
// IST, so the clock time is read off the text as it is (no time zone arithmetic). A part that the visit
// does not have is null or 0, never a placeholder: the row simply does not show it.
export function savedRowModel(visit, todayIso) {
  const time = SAVED_TIME.exec(visit.created_at || "");
  const bp = visit.record && visit.record.bp ? visit.record.bp.value : null;
  const danger = visit.danger || [];
  return {
    name: visit.beneficiary_name,
    dateText: formatDate(visit.visit_date, todayIso),
    time: time ? time[1] : null,
    bp: bp ? `${bp.sys}/${bp.dia}` : null,
    corrections: visit.corrections || 0,
    hasDanger: danger.length > 0,
    dangerQuote: danger.length > 0 ? danger[0].source_quote || null : null,
  };
}

export function formatTimer(ms) {
  const total = Math.max(0, Math.floor((Number.isFinite(ms) ? ms : 0) / 1000));
  const minutes = String(Math.floor(total / 60)).padStart(2, "0");
  const seconds = String(total % 60).padStart(2, "0");
  return `${minutes}:${seconds}`;
}

export function pushLevel(levels, rms) {
  const level = Number.isFinite(rms) ? Math.min(1, Math.max(0, rms)) : 0;
  return [...levels, level].slice(-MAX_LEVELS);
}

export function dueChip(days) {
  if (days === 0) return { key: "due.today" };
  if (days === 1) return { key: "due.tomorrow" };
  if (days === 2) return { key: "due.day_after" };
  if (days < 0) return { key: "due.overdue" };
  return { key: "due.in_days", n: days };
}

// Red when any flag is red; a yellow "check" is never dropped, so its chip follows the red ones.
export function dangerBanner(flags) {
  if (!flags || flags.length === 0) return null;
  const red = flags.filter((f) => f.level === "red");
  const check = flags.filter((f) => f.level !== "red");
  return {
    level: red.length > 0 ? "red" : "check",
    chips: [...red, ...check].map((f) => f.source_quote),
  };
}

// The words of the banner by level: its title, the English gloss, the accessible name and the line
// that says what to do. A yellow "check" is a doubt, so it never carries the red level's "at once".
// An unknown level is shown as red: the banner may over-warn, it must not under-warn.
const DANGER_TEXT_KEYS = Object.freeze({
  red: Object.freeze({
    title: "danger.title",
    gloss: "danger.gloss",
    label: "danger.label",
    action: "danger.action",
  }),
  check: Object.freeze({
    title: "danger.check",
    gloss: "danger.check_gloss",
    label: "danger.check_label",
    action: "danger.check_action",
  }),
});

export const dangerTexts = (level) =>
  DANGER_TEXT_KEYS[level] || DANGER_TEXT_KEYS.red;

// Voice can add a sign or raise it from check to red; nothing here ever removes one.
export function mergeDanger(prev = [], next = []) {
  const byCode = new Map();
  for (const flag of prev) byCode.set(flag.code, flag);
  for (const flag of next) {
    const known = byCode.get(flag.code);
    if (!known || (known.level !== "red" && flag.level === "red"))
      byCode.set(flag.code, flag);
  }
  return [...byCode.values()];
}

function sourceKeyFor(key, origin, draftSource) {
  switch (origin) {
    case "speech":
      return draftSource === "typed" ? "src.typed" : "src.voice";
    case "sample":
      return "src.voice";
    case "correction":
      return "src.correction";
    case "default":
      return "src.default";
    case "button":
      return key === "beneficiary" ? "src.list" : "src.button";
    default:
      return null;
  }
}

const plainNumber = (v) => ({ valueText: String(v), dataValue: String(v) });
const isoDate = (v, ctx) => ({
  valueText: formatDate(v, ctx.todayIso),
  dataValue: v,
});

// How each value is shown: a literal valueText, or a dictionary valueKey; dataValue feeds data-value.
const SHOW = Object.freeze({
  beneficiary: (v) => ({ valueText: v.name, dataValue: v.id }),
  visit_type: (v) => ({ valueKey: `visit.${v}`, dataValue: v }),
  visit_date: isoDate,
  bp: (v) => ({
    valueText: `${v.sys}/${v.dia}`,
    dataValue: `${v.sys}/${v.dia}`,
  }),
  weight_kg: plainNumber,
  temperature: (v) => ({
    valueText: `${v.value} °${v.unit}`,
    dataValue: `${v.value}${v.unit}`,
  }),
  hb_g_dl: plainNumber,
  ifa_given: (v) => ({
    valueKey: v ? "ifa.given" : "ifa.not_given",
    dataValue: String(v),
  }),
  referral_to: (v) => ({ valueText: v, dataValue: v }),
  follow_up_date: isoDate,
});

function missingValueKey(key, fld, ctx) {
  if (REQUIRED_KEYS.has(key)) return "field.required";
  if (fld && fld.uncertain) return "field.unsure";
  if (key === "bp" && ctx.visitType === "antenatal") return "field.none_said"; // C11: missing BP stays amber
  return null;
}

function fieldRow(key, fld, ctx) {
  const base = {
    key,
    labelKey: `field.${key}`,
    quote: (fld && fld.source_quote) || null,
    required: REQUIRED_KEYS.has(key),
  };
  const value = fld ? fld.value : null;
  if (value === null || value === undefined) {
    const valueKey = missingValueKey(key, fld, ctx);
    if (valueKey === null) return null;
    return {
      ...base,
      status: "amber",
      valueText: null,
      valueKey,
      sourceKey: null,
      dataValue: "",
    };
  }
  const shown = SHOW[key](value, ctx);
  return {
    ...base,
    status: fld.uncertain ? "amber" : "ok",
    valueText: shown.valueText ?? null,
    valueKey: shown.valueKey ?? null,
    sourceKey: sourceKeyFor(key, fld.origin, ctx.draftSource),
    dataValue: shown.dataValue,
    ...unsureMarker(Boolean(fld.uncertain)),
  };
}

function symptomsRow(record, t) {
  const items = record.symptoms || [];
  if (items.length === 0) return null;
  const parts = items.map((s) =>
    s.negated ? t("symptom.negated", { q: s.source_quote }) : s.source_quote,
  );
  const doubtful = items.some((s) => s.uncertain);
  return {
    key: "symptoms",
    labelKey: "field.symptoms",
    status: doubtful ? "amber" : "ok",
    valueText: parts.join(", "),
    valueKey: null,
    quote: null,
    sourceKey: null,
    required: false,
    dataValue: items.map((s) => `${s.negated ? "no:" : ""}${s.id}`).join(","),
    ...unsureMarker(doubtful),
  };
}

// An empty list reads "not said", never "no danger": the app cannot know that.
function dangerRow(record) {
  const flags = record.danger_signs || [];
  const base = {
    key: "danger_signs",
    labelKey: "field.danger_signs",
    quote: null,
    sourceKey: null,
    required: false,
  };
  if (flags.length === 0) {
    return {
      ...base,
      status: "none",
      valueText: null,
      valueKey: "field.none_said",
      dataValue: "",
    };
  }
  const doubtful = flags.some((f) => f.level !== "red");
  return {
    ...base,
    status: doubtful ? "amber" : "ok",
    valueText: flags.map((f) => f.source_quote).join(", "),
    valueKey: null,
    dataValue: flags.map((f) => f.code).join(","),
    ...unsureMarker(doubtful),
  };
}

export function rowsFromRecord(record, { t, todayIso, draftSource }) {
  const visitType = record.visit_type ? record.visit_type.value : null;
  const ctx = { todayIso, draftSource, visitType };
  const rows = [];
  for (const key of ROW_ORDER) {
    let row;
    if (key === "symptoms") row = symptomsRow(record, t);
    else if (key === "danger_signs") row = dangerRow(record);
    else row = fieldRow(key, record[key], ctx);
    if (row) rows.push(row);
  }
  return rows;
}

export const AUTO_READBACK_DELAY_MS = 1500;

export const ASK_TOAST = Object.freeze({
  which_field: "correct.unclear",
  one_at_a_time: "correct.multi",
  need_value: "field.required",
  repeat: "mic.no_speech",
  reask: "confirm.prompt",
  name_pick: "ask.name_pick",
});

const REPLY_ACTION = Object.freeze({
  patch: "patch",
  confirm: "confirm",
  ignore: "ignore",
  stop_tts: "stop",
});
const MAX_VOICE_CORRECTIONS = 3;
const MAX_VOICE_TIMEOUTS = 2;

// What the page does with one reply from /api/reply; an unknown command is ignored, never acted on.
export function replyAction(command) {
  if (command.kind === "ask")
    return { action: "ask", toastKey: ASK_TOAST[command.ask] || null };
  return { action: REPLY_ACTION[command.kind] || "ignore", toastKey: null };
}

// After 3 corrections or 2 silent turns the spoken loop stops and the buttons take over.
export function voiceTurnAllowed({ corrections, timeouts }) {
  return corrections < MAX_VOICE_CORRECTIONS && timeouts < MAX_VOICE_TIMEOUTS;
}

const SAMPLE_REPLY_STATES = new Set(["review", "readback", "awaiting-confirm"]);

// The sample buttons are for the demo: a spoken or typed report never shows them, so a recorded clip
// can neither replace it nor answer for it. The start button stays while there is no draft at all.
export function sampleControls({ draft, state }) {
  const isSample = draft !== null && draft.source === "sample";
  return {
    start: draft === null || isSample,
    reply: isSample && SAMPLE_REPLY_STATES.has(state),
  };
}
