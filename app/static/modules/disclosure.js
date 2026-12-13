// One disclosure: a real button, the panel it controls, and the one open state they share. The button says it with
// aria-expanded, the panel with data-open; the style sheet shows the panel only while data-open is "true" (a closed
// panel is not drawn, so it is not in the reading order or the tab order either). Nothing here moves the focus
// unless it is asked to: closing with `focus: true` hands the focus back to the button, which is what Escape does.
export function createDisclosure({ button, panel, onChange = () => {} }) {
  const isOpen = () => button.getAttribute("aria-expanded") === "true";
  const set = (open) => {
    button.setAttribute("aria-expanded", String(open));
    panel.dataset.open = String(open);
    onChange(open);
    return open;
  };
  set(false);
  return {
    isOpen,
    open: () => set(true),
    toggle: () => set(!isOpen()),
    // Returns whether it was open, so a key handler knows if it used the key.
    close({ focus = false } = {}) {
      const wasOpen = isOpen();
      set(false);
      if (focus) button.focus();
      return wasOpen;
    },
  };
}

// Escape closes an open disclosure from anywhere inside `region` and puts the focus back on its button. The key is
// stopped there, so it is not also read as "stop the read-back" by the page.
export function closeOnEscape(region, disclosure) {
  region.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !disclosure.isOpen()) return;
    event.stopPropagation?.();
    disclosure.close({ focus: true });
  });
}
