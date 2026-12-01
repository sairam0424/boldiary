// One outline that comes and goes: the page's way of saying "this is the one that changed". The style sheet
// draws it (and draws it still, without the fade, for a reader who asked for less motion).
export const FLASH_MS = 1600;

export function flashOnce(element, setTimeoutImpl = setTimeout) {
  if (!element) return;
  element.classList.add("flash");
  setTimeoutImpl(() => element.classList.remove("flash"), FLASH_MS);
}
