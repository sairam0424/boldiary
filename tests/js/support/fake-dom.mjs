// A small DOM built from the real index.html, so the page controller can be driven in Node without a
// browser. It is a double of the browser, not a replacement for any code under test: it supports only
// what app.js and the modules use, and it throws on a selector it does not know.

const VOID_TAGS = new Set(["meta", "link", "input", "br", "hr", "img", "source", "area", "base", "col", "wbr"]);
const ENTITIES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };
const camel = (name) => name.replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
const decode = (text) => text.replace(/&(?:amp|lt|gt|quot|#39);/g, (entity) => ENTITIES[entity]);

const textNode = (data) => ({ nodeType: 3, data, parentNode: null });

// ---- selectors: compound parts joined by spaces, each [tag][#id][.class]*[attr][=value] ----

function parseCompound(source) {
  const compound = { tag: null, id: null, classes: [], attrs: [] };
  const pattern = /^([a-z][a-z0-9-]*)|^#([\w-]+)|^\.([\w-]+)|^\[([\w-]+)(?:="([^"]*)")?\]/i;
  let rest = source;
  while (rest.length > 0) {
    const match = pattern.exec(rest);
    if (!match) throw new Error(`fake DOM: unsupported selector part "${source}"`);
    if (match[1]) compound.tag = match[1].toLowerCase();
    else if (match[2]) compound.id = match[2];
    else if (match[3]) compound.classes.push(match[3]);
    else compound.attrs.push([match[4], match[5]]);
    rest = rest.slice(match[0].length);
  }
  return compound;
}

function parseSelector(selector) {
  const parts = selector.match(/(?:\[[^\]]*\]|[^\s[])+/g) || [];
  if (parts.length === 0) throw new Error(`fake DOM: empty selector "${selector}"`);
  return parts.map(parseCompound);
}

function matchesCompound(element, compound) {
  if (compound.tag && element.localName !== compound.tag) return false;
  if (compound.id && element.id !== compound.id) return false;
  for (const name of compound.classes) if (!element.classList.contains(name)) return false;
  for (const [name, value] of compound.attrs) {
    if (!element.attributes.has(name)) return false;
    if (value !== undefined && element.attributes.get(name) !== value) return false;
  }
  return true;
}

function matchesChain(element, chain) {
  if (!matchesCompound(element, chain.at(-1))) return false;
  let at = chain.length - 2;
  for (let up = element.parentNode; at >= 0 && up && up.nodeType === 1; up = up.parentNode)
    if (matchesCompound(up, chain[at])) at -= 1;
  return at < 0;
}

export class FakeElement {
  constructor(doc, tag, attributes = {}) {
    this.nodeType = 1;
    this.ownerDocument = doc;
    this.localName = tag.toLowerCase();
    this.tagName = tag.toUpperCase();
    this.attributes = new Map(Object.entries(attributes));
    this.childNodes = [];
    this.parentNode = null;
    this.listeners = new Map();
    this.dataset = {};
    this.value = "";
    for (const [name, value] of this.attributes)
      if (name.startsWith("data-")) this.dataset[camel(name.slice(5))] = value;
    this.classList = {
      contains: (name) => (this.attributes.get("class") || "").split(/\s+/).includes(name),
      add: (name) => {
        if (!this.classList.contains(name))
          this.attributes.set("class", `${this.attributes.get("class") || ""} ${name}`.trim());
      },
      remove: (name) =>
        this.attributes.set(
          "class",
          (this.attributes.get("class") || "").split(/\s+/).filter((c) => c && c !== name).join(" "),
        ),
    };
  }

  get id() {
    return this.attributes.get("id") || "";
  }

  get hidden() {
    return this.attributes.has("hidden");
  }

  set hidden(value) {
    if (value) this.attributes.set("hidden", "");
    else this.attributes.delete("hidden");
  }

  get disabled() {
    return this.attributes.has("disabled");
  }

  set disabled(value) {
    if (value) this.attributes.set("disabled", "");
    else this.attributes.delete("disabled");
  }

  get placeholder() {
    return this.attributes.get("placeholder") || "";
  }

  set placeholder(value) {
    this.attributes.set("placeholder", String(value));
  }

  get children() {
    return this.childNodes.filter((node) => node.nodeType === 1);
  }

  get textContent() {
    return this.childNodes.map((node) => (node.nodeType === 3 ? node.data : node.textContent)).join("");
  }

  set textContent(value) {
    this._detach();
    const text = String(value);
    this.childNodes = text === "" ? [] : [Object.assign(textNode(text), { parentNode: this })];
  }

  _detach() {
    for (const node of this.childNodes) node.parentNode = null;
    this.childNodes = [];
  }

  append(...nodes) {
    for (const node of nodes) {
      const child = typeof node === "string" ? textNode(node) : node;
      child.parentNode = this;
      this.childNodes.push(child);
    }
  }

  replaceChildren(...nodes) {
    this._detach();
    this.append(...nodes);
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
    if (name.startsWith("data-")) this.dataset[camel(name.slice(5))] = String(value);
  }

  getAttribute(name) {
    return this.attributes.has(name) ? this.attributes.get(name) : null;
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  _descendants() {
    return this.children.flatMap((child) => [child, ...child._descendants()]);
  }

  querySelectorAll(selector) {
    const chain = parseSelector(selector);
    return this._descendants().filter((element) => matchesChain(element, chain));
  }

  querySelector(selector) {
    return this.querySelectorAll(selector)[0] || null;
  }

  closest(selector) {
    const chain = parseSelector(selector);
    for (let up = this; up && up.nodeType === 1; up = up.parentNode)
      if (matchesChain(up, chain)) return up;
    return null;
  }

  contains(other) {
    for (let up = other; up; up = up.parentNode) if (up === this) return true;
    return false;
  }

  // Hidden itself or inside something hidden, disabled, or taken out of the page: the browser will not
  // give it focus, and an element that has it loses it.
  get isGone() {
    if (this.disabled) return true;
    if (!this.ownerDocument.body.contains(this)) return true;
    for (let up = this; up && up.nodeType === 1; up = up.parentNode) if (up.hidden) return true;
    return false;
  }

  focus() {
    if (this.isGone) return;
    this.ownerDocument.focused = this;
  }

  blur() {
    if (this.ownerDocument.focused === this) this.ownerDocument.focused = null;
  }

  addEventListener(type, handler) {
    this.listeners.set(type, [...(this.listeners.get(type) || []), handler]);
  }

  removeEventListener(type, handler) {
    this.listeners.set(
      type,
      (this.listeners.get(type) || []).filter((known) => known !== handler),
    );
  }

  // Runs the listeners of one event type, like a dispatch.
  fire(type, init = {}) {
    const event = { type, target: this, defaultPrevented: false, preventDefault() {}, ...init };
    for (const handler of this.listeners.get(type) || []) handler(event);
    return event;
  }

  // A click as a user makes it: nothing happens on a button that is hidden or disabled.
  click() {
    if (this.isGone) return false;
    this.focus();
    this.fire("click");
    return true;
  }

  getContext() {
    return null; // the waveform is not under test
  }
}

export class FakeDocument {
  constructor(html) {
    this.focused = null;
    this.listeners = new Map();
    this.body = new FakeElement(this, "body");
    this.documentElement = new FakeElement(this, "html");
    this.documentElement.append(this.body);
    if (html) parseInto(this, html);
  }

  // Like the browser: an element that became hidden or disabled no longer holds the focus.
  get activeElement() {
    return this.focused && !this.focused.isGone ? this.focused : this.body;
  }

  createElement(tag) {
    return new FakeElement(this, tag);
  }

  getElementById(id) {
    return this.body._descendants().find((element) => element.id === id) || null;
  }

  querySelector(selector) {
    return this.body.querySelector(selector);
  }

  querySelectorAll(selector) {
    return this.body.querySelectorAll(selector);
  }

  addEventListener(type, handler) {
    this.listeners.set(type, [...(this.listeners.get(type) || []), handler]);
  }

  removeEventListener() {}

  fire(type, init = {}) {
    const event = { type, defaultPrevented: false, preventDefault() {}, ...init };
    for (const handler of this.listeners.get(type) || []) handler(event);
    return event;
  }
}

function parseAttributes(source) {
  const attributes = {};
  for (const match of source.matchAll(/([\w:-]+)(?:\s*=\s*"([^"]*)")?/g))
    attributes[match[1]] = match[2] === undefined ? "" : decode(match[2]);
  return attributes;
}

// Builds the elements of <body> from the page markup. Scripts are not run.
function parseInto(doc, html) {
  const body = /<body[^>]*>([\s\S]*)<\/body>/.exec(html);
  const source = (body ? body[1] : html).replace(/<!--[\s\S]*?-->/g, "").replace(/<script[\s\S]*?<\/script>/g, "");
  const bodyTag = /<body([^>]*)>/.exec(html);
  if (bodyTag) {
    for (const [name, value] of Object.entries(parseAttributes(bodyTag[1])))
      doc.body.setAttribute(name, value);
  }
  const stack = [doc.body];
  const token = /<(\/?)([a-z][a-z0-9]*)([^>]*)>|([^<]+)/gi;
  for (const match of source.matchAll(token)) {
    const top = stack.at(-1);
    if (match[4] !== undefined) {
      if (match[4] !== "") top.append(textNode(decode(match[4])));
    } else if (match[1] === "/") {
      if (stack.length > 1) stack.pop();
    } else {
      const tag = match[2].toLowerCase();
      const element = new FakeElement(doc, tag, parseAttributes(match[3].replace(/\/$/, "")));
      top.append(element);
      if (!VOID_TAGS.has(tag)) stack.push(element);
    }
  }
}

export function fakeWindow() {
  const listeners = new Map();
  return {
    isSecureContext: false,
    listeners,
    addEventListener(type, handler) {
      listeners.set(type, [...(listeners.get(type) || []), handler]);
    },
    removeEventListener(type, handler) {
      listeners.set(
        type,
        (listeners.get(type) || []).filter((known) => known !== handler),
      );
    },
    count: (type) => (listeners.get(type) || []).length,
  };
}
