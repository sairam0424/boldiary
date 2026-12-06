// Below 600 px the sample voice and the mute switch leave the card of the microphone: the mute switch is an icon in
// the title row and the sample voice stands in the status strip, next to the demo chip. From 600 px they are back in
// #tools, where index.html has them. The same two nodes move, so their ids, listeners and state go with them; the
// markup of the page is not rewritten and nothing here decides anything. The mute switch follows the dark-mode
// switch when there is one, so the keyboard meets them in the order the eye does: theme, then mute.
export const PHONE_QUERY = "(max-width: 599px)";

export function placePhoneTools(doc = globalThis.document, win = globalThis) {
  const query = win.matchMedia?.(PHONE_QUERY);
  const part = (id) => doc?.getElementById(id);
  const title = doc?.querySelector("#topbar h1");
  const [sample, mute, tools, chip, theme] = ["sample-button", "mute-toggle", "tools", "demo-chip", "theme-toggle"].map(part);
  if (!query || !title || !sample || !mute || !tools || !chip) return;
  const place = () => {
    if (query.matches) {
      (theme ?? title).after(mute);
      chip.after(sample);
    } else tools.prepend(sample, mute);
  };
  place();
  query.addEventListener("change", place);
}
