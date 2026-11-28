// What the page does so a draft that is not saved yet is never lost quietly.

// Asks before the page is closed or reloaded, but only while a draft is waiting to be saved.
export function createUnsavedGuard(win) {
  const ask = (event) => {
    event.preventDefault();
    event.returnValue = "";
  };
  let attached = false;
  return {
    sync(hasUnsavedDraft) {
      if (hasUnsavedDraft && !attached)
        win.addEventListener("beforeunload", ask);
      else if (!hasUnsavedDraft && attached)
        win.removeEventListener("beforeunload", ask);
      attached = Boolean(hasUnsavedDraft);
    },
  };
}

// A failed save is shown until the draft is edited or saved: a toast fades while the draft is still
// only on this screen. `show` and `clear` write to the page's alert region.
export function createSaveAlert({ show, clear }) {
  let active = false;
  return {
    get active() {
      return active;
    },
    fail() {
      active = true;
      show();
    },
    clear() {
      if (!active) return;
      active = false;
      clear();
    },
  };
}
