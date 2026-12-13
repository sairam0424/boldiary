// A screen reader reads a Hindi element in the Hindi voice, so "ANM", "BP 150/100" or "localhost:3000" in the
// middle of a Hindi line would come out as Hindi letters. Each English run is given its own span marked
// lang="en". A run starts at a Latin letter and goes on over letters, digits and the marks of an address
// or a number (: . / -); words and numbers that follow it, separated by spaces, belong to it ("BP 150/100").
// A number with no Latin letter before it ("5 दिन") is not English and is left as it is.
const ENGLISH_RUN =
  /[A-Za-z][A-Za-z0-9:./-]*(?:\s+[A-Za-z0-9][A-Za-z0-9:./-]*)*/g;

function englishSpan(text) {
  const span = document.createElement("span");
  span.setAttribute("lang", "en");
  span.textContent = text;
  return span;
}

// The nodes of a text, in order: plain strings for the Hindi, spans for the English. Read back, the nodes
// are the text that was given. They are put in with replaceChildren(...nodes), so nothing becomes markup.
export function langRuns(text) {
  const source = String(text ?? "");
  const nodes = [];
  let from = 0;
  for (const found of source.matchAll(ENGLISH_RUN)) {
    if (found.index > from) nodes.push(source.slice(from, found.index));
    nodes.push(englishSpan(found[0]));
    from = found.index + found[0].length;
  }
  if (from < source.length) nodes.push(source.slice(from));
  return nodes;
}
