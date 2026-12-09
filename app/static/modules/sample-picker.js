// The About sheet's sample picker, the pure part: which demo clips to offer, and in what order.
// It takes the public list of /api/fixtures (no spoken text, by design) and returns fresh
// {id, label_hi, label_en} entries. No page access, no network, no other modules: the wiring lives elsewhere.
//
// The three stories, in the order a judge should try them: the full story with the danger banner, a normal
// visit (the banner stays away, so the page does not cry wolf) and a negation. They sit in ONE constant, so
// the muted batch can drop or swap a clip without touching any logic. A clip may stay only if, run once
// through the real engine, its draft matches its label; `danger_bp` is the spare danger clip if the Laxmi
// result differs on the day.
export const STORY_IDS = Object.freeze([
  "demo_visit_laxmi",
  "followup_corrected",
  "no_fever",
]);
const MAX_SAMPLES = 3;
const REPORT_MODE = "report"; // the `mode` field that /api/fixtures exposes for a clip that tells a visit

// True only for a string that is one of the story ids; anything else, including a non-string, is false.
export const isStoryId = (id) => STORY_IDS.includes(id);

// A label counts only if it is real text: the picker never invents one.
const hasText = (value) => typeof value === "string" && value.trim() !== "";

// The first listing of an id decides, as in the page's own clip lookup, so what is offered is what would play.
const listing = (list, id) =>
  list.find((c) => c !== null && typeof c === "object" && c.id === id);

const offerable = (c) =>
  c !== undefined &&
  c.mode === REPORT_MODE &&
  hasText(c.label_hi) &&
  hasText(c.label_en);

// At most three entries, in STORY_IDS order, limited to what the list really holds. Never throws.
export function chooseSamples(fixtures) {
  const list = Array.isArray(fixtures) ? fixtures : [];
  return STORY_IDS.map((id) => listing(list, id))
    .filter(offerable)
    .slice(0, MAX_SAMPLES)
    .map(({ id, label_hi, label_en }) => ({ id, label_hi, label_en }));
}
