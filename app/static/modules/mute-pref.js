// The mute choice lasts as long as the tab, not longer. It is kept in sessionStorage under "bd-muted" ("1" when
// muted, no key when not), so a phone that discards a background tab and reloads it does not start speaking
// the read-back, patient names included, that she had silenced; a new visit in a new tab starts with the voice
// on, so the safety read-back is never silently off. A missing value, any other value, or storage that throws
// means not muted. The window is always handed in (never the bare global), and nothing runs at import.
export const MUTE_KEY = "bd-muted";
const MUTED = "1";

export function sessionStorageOf(win) {
  try {
    return win?.sessionStorage ?? null;
  } catch {
    return null; // reaching storage can throw (cookies off, private mode): the choice then lasts for the page
  }
}

export function readMuted(storage) {
  try {
    return storage?.getItem(MUTE_KEY) === MUTED;
  } catch {
    return false;
  }
}

export function saveMuted(storage, muted) {
  try {
    if (muted) storage?.setItem(MUTE_KEY, MUTED);
    else storage?.removeItem(MUTE_KEY);
    return Boolean(storage);
  } catch {
    return false; // the choice still holds for this page
  }
}
