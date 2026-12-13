// The words heard so far. Each kind keeps one span of its own in the page. A partial changes many times
// a second, so it is hidden from assistive technology; the final text is touched only when it grows, so
// a screen reader says each final stretch of words once and never the same sentence again.
function transcriptSpan(target, kind) {
  const found = target.querySelector(`.${kind}`);
  if (found) return found;
  const created = document.createElement("span");
  created.setAttribute("class", kind);
  if (kind === "partial") created.setAttribute("aria-hidden", "true");
  target.append(created);
  return created;
}

const setTextIfChanged = (element, text) => {
  if (element.textContent !== text) element.textContent = text;
};

export function renderTranscript({ finalText, partialText }) {
  const target = document.getElementById("transcript");
  setTextIfChanged(transcriptSpan(target, "final"), finalText || "");
  setTextIfChanged(
    transcriptSpan(target, "partial"),
    partialText ? `${finalText ? " " : ""}${partialText}` : "",
  );
}
