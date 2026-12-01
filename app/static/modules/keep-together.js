// Where a text holds a pair of numbers joined by a slash with a space beside it ("150 / 100"), the pair must
// stay on one line: broken across two it reads as two numbers. The text is cut into runs and the page keeps
// each `whole` run in a span that does not wrap, so the words of the text are the same words (nothing is
// inserted into them). A pair with no space ("150/100") has no place to break and is left as it is.
// Pure: no DOM here.
const NUMBER_PAIR = /\d+(?:\s*\/\s*\d+)+/g;
const HAS_SPACE = /\s/;

export function numberRuns(text) {
  const runs = [];
  let from = 0;
  for (const match of text.matchAll(NUMBER_PAIR)) {
    if (!HAS_SPACE.test(match[0])) continue;
    if (match.index > from)
      runs.push({ text: text.slice(from, match.index), whole: false });
    runs.push({ text: match[0], whole: true });
    from = match.index + match[0].length;
  }
  if (from < text.length) runs.push({ text: text.slice(from), whole: false });
  return runs;
}
