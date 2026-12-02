// The words of one chip of the danger banner. A check chip of the blood pressure reads "बीपी 150 / 100", not a bare
// pair of numbers: the label of the BP row (field.bp, a word the page already has) goes in front of the heard words,
// unless they name the pressure themselves. Every other chip is the words as they were heard. Pure: no DOM here.
const BP_CHECK_CODE = "ANC_HIGH_BP";
const HAS_DIGIT = /\d/;
const NAMES_BP = /\bbp\b/i;

export function bpChipText(flag, quote, t) {
  const label = t("field.bp");
  if (flag?.code !== BP_CHECK_CODE || flag.level !== "check" || !HAS_DIGIT.test(quote)) return quote;
  return NAMES_BP.test(quote) || quote.includes(label) ? quote : `${label} ${quote}`;
}
