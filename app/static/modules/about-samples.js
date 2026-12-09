// The sample list of the About sheet, the view half: one button per sample, built with createElement and
// textContent only, so a label that comes from the API can never become markup. Both labels are shown exactly as
// the manifest gives them, the sample marker included: a button must not read like a real patient's visit. Pure: the list, the samples and
// the click handler are handed in, and nothing runs at import time. The wiring lives in app.js (lane R7-5b2).
import { isStoryId } from "./sample-picker.js";

function make(doc, tag, attrs, text) {
  const node = doc.createElement(tag);
  for (const [name, value] of Object.entries(attrs))
    node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function sampleItem(doc, sample, onPick) {
  const name = `about-sample-${sample.id}`;
  const button = make(doc, "button", {
    type: "button",
    id: name,
    "data-testid": name,
  });
  button.appendChild(
    make(doc, "span", { lang: "hi" }, sample.label_hi),
  );
  button.appendChild(
    make(doc, "small", { class: "gloss", lang: "en" }, sample.label_en),
  );
  button.addEventListener("click", () => {
    if (typeof onPick === "function" && isStoryId(sample.id)) onPick(sample.id);
  });
  const item = doc.createElement("li");
  item.appendChild(button);
  return item;
}

// Replaces whatever the list held with one <li><button> per sample.
export function renderSamples(list, samples, onPick) {
  const doc = list.ownerDocument;
  list.textContent = "";
  for (const sample of samples)
    list.appendChild(sampleItem(doc, sample, onPick));
}
