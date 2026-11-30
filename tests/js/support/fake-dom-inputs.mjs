// What a number box needs from the fake DOM, added without touching fake-dom.mjs: a `value` that is
// cleaned the way a browser cleans it for type="number", `min`, `max`, `step`, `type` and `inputMode`
// that read the attributes, and a keydown that travels up from the box to the page like a real key press.
// Importing this file installs the support on FakeElement, so import it before the page is started.
import { FakeElement } from "./fake-dom.mjs";

// A browser keeps a number box's value only when it is a valid floating-point number, and reads "" otherwise.
const FLOAT = /^-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/;

function cleaned(element, text) {
  const type = (element.attributes.get("type") || "text").toLowerCase();
  if (type === "number") return FLOAT.test(text) ? text : "";
  return text;
}

const reflect = (name, attribute = name) => ({
  configurable: true,
  get() {
    return this.attributes.has(attribute) ? this.attributes.get(attribute) : "";
  },
  set(next) {
    this.attributes.set(attribute, String(next));
  },
});

let installed = false;

export function installInputSupport() {
  if (installed) return;
  installed = true;
  Object.defineProperty(FakeElement.prototype, "value", {
    configurable: true,
    get() {
      return this.fieldValue ?? "";
    },
    set(next) {
      this.fieldValue = cleaned(this, String(next));
    },
  });
  for (const name of ["min", "max", "step", "type"])
    Object.defineProperty(FakeElement.prototype, name, reflect(name));
  Object.defineProperty(FakeElement.prototype, "inputMode", reflect("inputMode", "inputmode"));
}

installInputSupport();

// Types into a box the way a person does: the value changes, then the box says so.
export function typeInto(element, text) {
  element.value = text;
  element.fire("input");
}

// A key press: the event starts at `target` and goes up through its parents to the document, like a
// browser's. A listener can stop it or cancel its default; the event is returned so a test can look.
export function pressKey(target, key, init = {}) {
  const event = {
    type: "keydown",
    key,
    target,
    defaultPrevented: false,
    stopped: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
    stopPropagation() {
      this.stopped = true;
    },
    ...init,
  };
  for (let node = target; node && node.nodeType === 1 && !event.stopped; node = node.parentNode)
    for (const handler of node.listeners.get("keydown") || []) handler(event);
  if (!event.stopped)
    for (const handler of target.ownerDocument.listeners.get("keydown") || []) handler(event);
  return event;
}
