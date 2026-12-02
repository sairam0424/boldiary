// A failed save puts one green button, the retry, where Save was, and Save is not drawn while the notice stands.
// A focus that was on Save goes with it, so a keyboard or a screen reader is never left on a button that is gone.
export function followSaveToRetry(doc = document) {
  const retry = doc.getElementById("save-retry");
  if (retry && doc.activeElement === doc.getElementById("confirm-button"))
    retry.focus({ preventScroll: true });
}
