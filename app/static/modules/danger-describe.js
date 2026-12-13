// When the record card appears the focus goes to its heading. A red banner above it is already an alert,
// but a screen reader that lands on the heading would not say what the danger is. So, while the heading
// has the focus, the banner's title, chips and action are its description. The English line and the caveat
// are left out on purpose: the first is for the eye, the second would only make the description long.
const DESCRIPTION = "danger-title danger-chips danger-action";
const DESCRIBED_BY = "aria-describedby";

// Taken off once the focus leaves, so the focus coming back to the heading later (after Stop, when the Stop
// button goes) does not read the danger a second time. One function for every heading, so a heading
// described twice before it blurs still holds one listener.
function dropDescription(event) {
  event.target.removeAttribute(DESCRIBED_BY);
  event.target.removeEventListener("blur", dropDescription);
}

export function describeUntilBlur(heading, banner) {
  if (!heading || !banner) return;
  if (banner.hidden) {
    heading.removeAttribute(DESCRIBED_BY);
    return;
  }
  heading.setAttribute(DESCRIBED_BY, DESCRIPTION);
  heading.addEventListener("blur", dropDescription);
}
