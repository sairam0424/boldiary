// Whether a draft still holds a read-back that is true of it. The sentence is made once, from the
// report; a household card picked afterwards changes who the visit is for, so the sentence (and its
// clip) would name the wrong person or leave the name out. It is dropped, never replayed: the record
// card on screen is what she confirms or corrects from.

const NO_READBACK = Object.freeze({ text: "", clip: null });

export const hasReadback = (draft) =>
  Boolean(draft && draft.readback && draft.readback.text);

export const withoutReadback = (draft) => ({ ...draft, readback: NO_READBACK });

// `after` is what draftWithHousehold made of `before`: the same draft when the card changed nothing.
export const afterHouseholdChange = (before, after) =>
  after === before ? before : withoutReadback(after);
