// A household card was picked or put down while a draft exists. Only who the visit is for, and the
// visit type the card implies, change: the transcript is not read again, so corrections and danger
// signs added afterwards stay in the record that will be saved.

const FROM_CARD = "button";
const DEFAULT_TYPE = "default";
const REQUIRED = Object.freeze(["beneficiary", "visit_type"]);
const EMPTY_FLD = Object.freeze({
  value: null,
  source_quote: null,
  uncertain: false,
  origin: "speech",
});

const isEmpty = (fld) => fld.value === null || fld.value === undefined;
const missingRequired = (record) =>
  REQUIRED.filter((name) => isEmpty(record[name]));

// The card decides who the visit is for. A visit type that was spoken stays: the card only supplies
// a default. What stood there before the first card is kept, so putting the card down restores it.
function pickHousehold(draft, household) {
  const { record } = draft;
  const cardIsThere = record.beneficiary.origin === FROM_CARD;
  const typeIsSpoken =
    !isEmpty(record.visit_type) && record.visit_type.origin !== DEFAULT_TYPE;
  return {
    beneficiary: {
      value: { id: household.id, name: household.name_hi, score: 1 },
      source_quote: null,
      uncertain: false,
      origin: FROM_CARD,
    },
    visit_type: typeIsSpoken
      ? record.visit_type
      : {
          value: household.category,
          source_quote: null,
          uncertain: false,
          origin: DEFAULT_TYPE,
        },
    beforeCard: cardIsThere
      ? draft.beforeCard
      : { beneficiary: record.beneficiary, visit_type: record.visit_type },
  };
}

// Putting the card down removes only what the card put there; a name that was heard or corrected
// stays, and so does a visit type that was spoken. Null when the card had put nothing there.
function dropHousehold(draft) {
  const { record } = draft;
  if (record.beneficiary.origin !== FROM_CARD) return null;
  const before = draft.beforeCard || {
    beneficiary: EMPTY_FLD,
    visit_type: EMPTY_FLD,
  };
  const typeFromCard = record.visit_type.origin === DEFAULT_TYPE;
  return {
    beneficiary: before.beneficiary,
    visit_type: typeFromCard ? before.visit_type : record.visit_type,
    beforeCard: undefined,
  };
}

// `household` is a row of the household list ({id, name_hi, category}), or null for "no card".
export function draftWithHousehold(draft, household) {
  const change =
    household === null ? dropHousehold(draft) : pickHousehold(draft, household);
  if (change === null) return draft;
  const record = {
    ...draft.record,
    beneficiary: change.beneficiary,
    visit_type: change.visit_type,
  };
  return {
    ...draft,
    record,
    missing: missingRequired(record),
    beforeCard: change.beforeCard,
  };
}
