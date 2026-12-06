// Dark mode is opt-in. Light is the default for everyone, whatever the phone or the Mac prefers: nothing here
// asks the system about its colour scheme. The worker's choice is kept in localStorage under "bd-theme" ("dark"
// or "light"); a missing value, any other value, or storage that throws means light. theme-init.js puts the
// saved choice on <html> before the first paint; this module reads, applies and toggles it. Nothing runs at import.
export const THEME_KEY = "bd-theme";
export const DARK = "dark";
export const LIGHT = "light";

export function storageOf(win = globalThis) {
  try {
    return win.localStorage ?? null;
  } catch {
    return null; // reaching storage can throw (cookies off, private mode): the choice then lasts for the visit
  }
}

export function readTheme(storage) {
  try {
    return storage?.getItem(THEME_KEY) === DARK ? DARK : LIGHT;
  } catch {
    return LIGHT;
  }
}

export const currentTheme = (root) =>
  root.getAttribute("data-theme") === DARK ? DARK : LIGHT;

export function applyTheme(root, theme) {
  root.setAttribute("data-theme", theme === DARK ? DARK : LIGHT);
  return currentTheme(root);
}

export function saveTheme(storage, theme) {
  try {
    storage?.setItem(THEME_KEY, theme);
    return Boolean(storage);
  } catch {
    return false; // the choice still holds for this visit
  }
}

export function toggleTheme(root, storage) {
  const next = applyTheme(root, currentTheme(root) === DARK ? LIGHT : DARK);
  saveTheme(storage, next);
  return next;
}

// aria-pressed means "dark mode is on"; the button's name never changes.
export const syncToggle = (button, theme) =>
  button.setAttribute("aria-pressed", String(theme === DARK));

export function bindThemeToggle(button, root, storage) {
  if (!button || !root) return;
  syncToggle(button, applyTheme(root, readTheme(storage)));
  button.addEventListener("click", () =>
    syncToggle(button, toggleTheme(root, storage)),
  );
}
