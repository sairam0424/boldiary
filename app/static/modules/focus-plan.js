// Where the focus goes when the control that had it is hidden (Stop when the read-back ends, the
// record card when it is saved or cancelled). The browser would drop it to the page, and a keyboard or
// screen-reader user would lose their place. In order of preference; the first one that can take it wins.
export function focusFallbacks({ recordVisible }) {
  const afterRecord = ["mic-button", "typed-input"];
  return recordVisible ? ["record-heading", ...afterRecord] : afterRecord;
}
