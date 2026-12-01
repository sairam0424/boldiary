// DOM-only rendering. Every string reaches the page through textContent, so a transcript or a name
// can never become markup. Nothing here fetches, speaks or decides.
import { focusFallbacks } from "./focus-plan.js";
import { numberRuns } from "./keep-together.js";
import { BP_FIX } from "./numeric-fix.js";
import {
  dangerBanner,
  dangerTexts,
  dueChip,
  formatTimer,
  savedRowModel,
} from "./view-model.js";

const WAVE_BAR_PX = 4;
const WAVE_GAP_PX = 2;
const WAVE_MIN_BAR_PX = 3;
const WAVE_GAIN = 3; // speech is a small part of full scale, so the bars are drawn larger than the level
const TOAST_MS = 4000;
const CARD_TOAST_MS = 6000; // a failed save is told for longer than a hint: she must not miss it
const FLASH_MS = 1600;
const UNSURE_GLYPH = "?";
const NONE_SAID_KEY = "field.none_said"; // the value key of an empty BP (and of an empty danger list)
const FIX_OPEN_ID = "bp-fix-open";
const FIX_PANEL_ID = "numeric-fix";
const FIX_MESSAGE_ID = "numfix-message";
const FIX_SEND_ID = "numfix-send";
const FAULT_TONE = "error"; // the tone of a notice that tells of a fault
const SAVE_RETRY_ID = "save-retry";
const ERROR_ACTION_ID = "error-action";
const NEXT_TYPE = "type"; // the banner's button leads to the typed box
const NEXT_SAVE = "save"; // the banner's button saves again

const byId = (id) => document.getElementById(id);

function node(tag, { text, attrs = {}, data = {} } = {}, children = []) {
  const element = document.createElement(tag);
  if (text !== undefined && text !== null) element.textContent = text;
  for (const [name, value] of Object.entries(attrs))
    element.setAttribute(name, value);
  for (const [name, value] of Object.entries(data))
    element.dataset[name] = value;
  element.append(...children);
  return element;
}

function chip(text, kind) {
  return node("span", { text, attrs: { class: "chip" }, data: { kind } });
}

// The English line under a Hindi label, as the static page has it. A button made here is not in
// index.html, so the test that counts the glosses there does not see it: each one is given by hand.
const gloss = (text) =>
  node("small", { text, attrs: { class: "gloss", lang: "en" } });

// The nodes of a text in which each pair of numbers (150/100, 150 / 100) is one run that does not wrap, so a
// line never ends in the middle of it. The text itself, read back, is the text that was given.
const together = (text) =>
  numberRuns(String(text ?? "")).map((run) =>
    run.whole
      ? node("span", { text: run.text, attrs: { class: "nobr" } })
      : run.text,
  );

export function renderHouseholds({
  rows,
  selectedId,
  doneIds,
  dangerIds = new Set(),
  t,
  onSelect,
}) {
  const items = rows.map((row) => {
    const pressed = row.id === selectedId;
    const button = node(
      "button",
      { attrs: { type: "button", "aria-pressed": String(pressed) } },
      [
        node("span", { text: row.name_hi }),
        node("span", {
          text: t(`visit.${row.category}`),
          attrs: { class: "meta" },
        }),
        ...dueChips(row, doneIds, dangerIds, t),
      ],
    );
    button.addEventListener("click", () => onSelect(row.id));
    return node("li", { data: { id: row.id } }, [button]);
  });
  byId("household-list")
    .querySelector("ul")
    .replaceChildren(...items);
}

// A visit saved today is shown by the done chip alone: "today" beside "today's visit is done" would
// contradict itself. A saved visit that carried a danger sign keeps its red chip beside the done chip, so
// a household never reads as all well beside a green tick.
function dueChips(row, doneIds, dangerIds, t) {
  if (doneIds.has(row.id)) {
    const done = chip(t("household.done"), "done");
    return dangerIds.has(row.id)
      ? [done, chip(t("chip.danger"), "danger")]
      : [done];
  }
  if (row.due_days === null || row.due_days === undefined) return [];
  const due = dueChip(row.due_days);
  return [chip(t(due.key, { n: due.n }), "due")];
}

// The page waits for the speech engine only while it says "loading"; typed input never waits.
export function engineReadiness(status) {
  if (!status) return "false";
  const state = status.stt ? status.stt.state : "loading";
  if (state === "ready" || state === "degraded") return "true";
  if (state === "loading" || state === undefined) return "loading";
  return "false";
}

const ENGINE_TEXT_KEY = Object.freeze({
  ready: "status.ready",
  degraded: "status.ready",
  loading: "status.loading",
});

export function renderEngine(status, t) {
  const section = byId("engine-status");
  section.dataset.ready = engineReadiness(status);
  const text = (component) =>
    t(ENGINE_TEXT_KEY[component && component.state] || "status.unavailable");
  byId("engine-stt").textContent = text(status && status.stt);
  byId("engine-tts").textContent = text(status && status.tts);
  const models = status && status.models;
  byId("engine-models").textContent = models
    ? t("status.models", { n: models.loaded, m: models.total })
    : "";
  byId("engine-cloud").textContent =
    status && status.cloud && !status.cloud.key_set ? t("status.no_key") : "";
}

function rowText(row, t) {
  if (row.valueText !== null) return row.valueText;
  return row.valueKey ? t(row.valueKey) : "";
}

// The words that say a heard value is doubtful. The glyph is only a picture: a screen reader gets the
// words, so the cue never rests on colour or on a symbol alone.
function unsureNote(text) {
  return node("dd", { attrs: { class: "unsure" } }, [
    node("span", {
      text: UNSURE_GLYPH,
      attrs: { class: "unsure-glyph", "aria-hidden": "true" },
    }),
    node("span", { text }),
  ]);
}

// The button that opens the BP panel. It is the same on every BP row, whatever the row says, and it
// comes last in the row: the rows are compared by their text before and after a change.
function fixButton(t, onOpen) {
  const button = node(
    "button",
    {
      attrs: {
        id: FIX_OPEN_ID,
        "data-testid": FIX_OPEN_ID,
        type: "button",
        class: "row-fix",
        "aria-controls": FIX_PANEL_ID,
      },
    },
    [node("span", { text: t("numfix.open") }), gloss(t("numfix.open_gloss"))],
  );
  if (typeof onOpen === "function") button.addEventListener("click", onOpen);
  return button;
}

// A BP row with no number reads "not recorded" (the value key view-model.js gives it, the one the empty
// danger row shares) and then says what to do about it. The hint is a line of its own after the other
// lines of the row, so the button that it points to still comes last.
const fixHint = (t) =>
  node("dd", { text: t("numfix.hint"), attrs: { class: "hint" } });

function recordRow(row, t, onFixNumber) {
  const parts = [node("dd", {}, together(rowText(row, t)))];
  if (row.markerKey) parts.push(unsureNote(t(row.markerKey)));
  if (row.quote) {
    parts.push(
      node(
        "dd",
        { attrs: { class: "quote" } },
        together(`${t("field.said")}: ${row.quote}`),
      ),
    );
  }
  if (row.sourceKey) {
    parts.push(
      node("dd", { text: t(row.sourceKey), attrs: { class: "source" } }),
    );
  }
  if (row.key === BP_FIX.rowKey) {
    if (row.valueKey === NONE_SAID_KEY) parts.push(fixHint(t));
    parts.push(fixButton(t, onFixNumber));
  }
  const id = `record-${row.key}`;
  return node(
    "div",
    {
      attrs: { id, "data-testid": id },
      data: {
        status: row.status,
        source: row.sourceKey ? row.sourceKey.slice(4) : "",
        value: row.dataValue,
      },
    },
    [node("dt", { text: t(row.labelKey) }), ...parts],
  );
}

// `onFixNumber` is what the BP row's button does when pressed; a page that gives none still shows the button.
export function renderRecord({ rows, readbackText, t, onFixNumber }) {
  // The rows are drawn again after every change, so a button that has the focus is replaced by a new one.
  const heldOpener = document.activeElement?.id === FIX_OPEN_ID;
  byId("record-rows").replaceChildren(
    ...rows.map((row) => recordRow(row, t, onFixNumber)),
  );
  byId("readback-text").textContent = readbackText || "";
  byId("record-card").hidden = false;
  setDraftActionsHidden(false);
  syncOpenItems(t);
  if (heldOpener) focusNumericOpener();
}

// Listen, Change and Cancel stand beside the card, not in it: they go with it by the same attribute, so a
// button that had the focus is seen to lose it and the focus plan can move it.
function setDraftActionsHidden(hidden) {
  const actions = byId("draft-actions");
  if (actions) actions.hidden = hidden;
}

// ---- the open-items line beside Save ----
// The count is the rows that are amber on the screen right now: doubtful values and missing values that
// were expected. The grey empty danger-signs row is never counted (the app cannot know whether signs
// exist). A tap brings the first of them into view and puts the focus on its button, if it has one.
const OPEN_ITEMS_ID = "open-items";
let openItemsT = null;

const amberRows = () =>
  Array.from(byId("record-rows").children).filter(
    (row) => row.dataset.status === "amber",
  );

function jumpToFirstOpenItem() {
  const [first] = amberRows();
  if (!first) return;
  scrollInto(first, { block: "center" });
  const target = first.querySelector("button");
  if (target) target.focus({ preventScroll: true });
}

function syncOpenItems(t = openItemsT) {
  const button = byId(OPEN_ITEMS_ID);
  if (!button || !t) return;
  openItemsT = t;
  if (!button.dataset.bound) {
    button.dataset.bound = "1";
    button.addEventListener("click", jumpToFirstOpenItem);
  }
  const count = amberRows().length;
  button.dataset.count = String(count);
  button.querySelector("span").textContent =
    count === 1 ? t("review.open_one") : t("review.open_many", { n: count });
  button.hidden = count === 0;
}

// Scrolling is a courtesy only a browser can do. A page or a test double without the call is left alone.
// The room kept for the pinned bar is read from the bar as it is at this moment, so a scroll made in the
// same breath as the card appearing (before the bar has been measured by its observer) still clears it.
const scrollInto = (element, options) => {
  writeBarHeight();
  element?.scrollIntoView?.(options);
};

// The focus goes to the heading for the keyboard and for screen readers, and must not scroll: the browser
// would centre the heading, which leaves the amber row and the buttons below the first view. The page is
// then scrolled on purpose, to the danger banner, or to the card when there is no banner.
export function focusRecord() {
  byId("record-heading").focus({ preventScroll: true });
  const banner = byId("danger-banner");
  scrollInto(banner.hidden ? byId("record-card") : banner, { block: "start" });
  revealBpButton({ withRow: true });
}

// The danger banner is the one thing that must not leave the window because the page was scrolled for
// something else: a red flag she cannot see is worse than a button or a notice she has to scroll to. A
// scroll done for another element goes through here, and is taken back if it would push the banner, which
// she can see now, out of the window. A banner that is already out of sight is no reason to hold back.
// What she reads first of it is its head: the title and the chips. A scroll that was showing them and would
// no longer show them is taken back too, even if most of the banner is still in the window (the BP row of
// a heard BP stands below the date, and scrolling it above the pinned bar took the red head off the screen).
// The one exception is the scroll for the BP row that is an open item, see `keepHead` below.
const MIN_BANNER_VISIBLE_PX = 96;

// The parts of the banner she has to read first: its title, and its chips (which stand beside the title on a
// wide screen, so the first of them can be higher than it).
const dangerHeadParts = (banner) => [
  banner.querySelector?.("strong"),
  ...(banner.querySelectorAll?.("li") ?? []),
];

// Where the banner is now: how much of it is in the window, and whether the whole of its head is. A page
// without geometry (a test double) says nothing about either, and is taken to show the banner.
function dangerBannerView() {
  const banner = byId("danger-banner");
  if (!banner || banner.hidden) return { inWindow: false, headShown: false };
  const bottom = banner.getBoundingClientRect?.().bottom;
  const tops = dangerHeadParts(banner)
    .map((part) => part?.getBoundingClientRect?.().top)
    .filter(Number.isFinite);
  return {
    inWindow: bottom === undefined || bottom >= MIN_BANNER_VISIBLE_PX,
    headShown: tops.length > 0 && Math.min(...tops) >= 0,
  };
}

// `keepHead` is the strict half of the rule. A scroll made for the one thing she has to act on, the BP row that
// is missing, in doubt or just corrected, holds the banner by its bottom edge only: with a tall banner (five
// chips on a 320 px screen) its button still has to be had above the pinned bar.
function scrollKeepingDangerBanner(scroll, { keepHead = true } = {}) {
  const before = globalThis.scrollY;
  const was = dangerBannerView();
  scroll();
  const now = dangerBannerView();
  const lostBanner = was.inWindow && !now.inWindow;
  const lostHead = keepHead && was.headShown && !now.headShown;
  if (lostBanner || lostHead) globalThis.scrollTo?.(0, before);
}

// The BP row that is the open item of the draft: missing, in doubt or just corrected. On a small screen it is
// the first row, directly under the banner (the style sheet puts it there), and its button is what she has to
// press. A BP that was heard and is not in doubt stands below the date and is not worth the banner's head.
function bpRowIsOpenItem() {
  const { status, source } = byId(`record-${BP_FIX.rowKey}`)?.dataset ?? {};
  return status === "amber" || source === "correction";
}

// With large text or a small window the BP button can end up under the pinned bar. The button keeps a
// scroll margin as tall as the bar, so this moves the page only when the bar would cover it, and never so
// far that the danger banner leaves the window; with a BP that is not an open item, nor so far that the banner
// loses its head. The row it belongs to follows it, as far as the banner allows: the button stands on the
// header line of the row on a phone, so the value and the hint under it would otherwise be left behind the
// bar. It has a guard of its own, so that a row which cannot be had without the banner's head does not cost
// the page the button's scroll.
function revealBpButton({ withRow = false } = {}) {
  const guard = { keepHead: !bpRowIsOpenItem() };
  scrollKeepingDangerBanner(
    () => scrollInto(byId(FIX_OPEN_ID), { block: "nearest" }),
    guard,
  );
  if (withRow)
    scrollKeepingDangerBanner(
      () =>
        scrollInto(lowestPartOf(byId(`record-${BP_FIX.rowKey}`)), {
          block: "nearest",
        }),
      guard,
    );
}

// The part of a row that stands lowest on the screen (the row itself is the one the page scrolls to for a
// changed row; its parts carry the room for the bar too).
function lowestPartOf(row) {
  let lowest = null;
  let bottom = -Infinity;
  for (const part of row?.children ?? []) {
    const box = part.getBoundingClientRect?.();
    if (box && box.bottom > bottom) {
      bottom = box.bottom;
      lowest = part;
    }
  }
  return lowest;
}

// After a save the next visit is what she looks at, and the list of households is a screen below the mic.
export function revealHouseholds() {
  scrollInto(byId("household-list"), { block: "start" });
}

const isHidden = (element) => Boolean(element.closest("[hidden]"));
const cannotTakeFocus = (element) =>
  element.disabled === true || isHidden(element);

// A control that has the focus and is then hidden or switched off would drop it to the page. `held` is
// what had the focus before the change; if that cannot keep it now, the focus goes to the first of
// `ids` (by default the usual places, see focus-plan.js) that can take it.
function keepFocus(held, ids = null) {
  if (!held || held === document.body || !cannotTakeFocus(held)) return;
  const recordVisible = !byId("record-card").hidden;
  for (const id of ids || focusFallbacks({ recordVisible })) {
    const target = byId(id);
    if (!target || cannotTakeFocus(target)) continue;
    target.focus();
    if (document.activeElement === target) return;
  }
}

export function hideRecord() {
  const held = document.activeElement;
  byId("record-card").hidden = true;
  byId("record-rows").replaceChildren();
  byId("readback-text").textContent = "";
  const openItems = byId(OPEN_ITEMS_ID);
  if (openItems) openItems.hidden = true;
  setDraftActionsHidden(true);
  // The panel stands beside the card, not in it, so it is hidden first: a box that has the focus is then
  // seen to be unable to keep it. It is emptied after the focus is placed: taken out of the page it could
  // no longer be asked.
  const panel = byId(FIX_PANEL_ID);
  if (panel) panel.hidden = true;
  keepFocus(held);
  emptyNumericFix();
}

// ---- the BP panel: two number boxes under the rows ----
// The panel stands outside #record-rows because the rows are drawn again after every change, and a panel
// inside them would lose what was typed. It is built when it is opened and emptied when it is closed.

const fieldId = (name) => `numfix-${name}`;

function numberBox(field, t) {
  const id = fieldId(field.name);
  const input = node("input", {
    attrs: {
      id,
      "data-testid": id,
      type: "number",
      inputmode: "numeric",
      min: String(field.min),
      max: String(field.max),
      step: "1",
      autocomplete: "off",
    },
  });
  const label = node("label", { attrs: { for: id } }, [
    node("span", { text: t(field.labelKey) }),
    gloss(t(field.glossKey)),
  ]);
  // The range is printed under the box before any error, so a number outside it is never a surprise.
  const rangeId = `${id}-range`;
  input.setAttribute("aria-describedby", rangeId);
  const range = node("span", {
    text: `${field.min}\u2013${field.max}`,
    attrs: { id: rangeId, class: "numfix-range" },
  });
  return {
    input,
    group: node("div", { attrs: { class: "numfix-field" } }, [
      label,
      input,
      range,
    ]),
  };
}

function panelButton(id, text, glossText) {
  return node("button", { attrs: { id, "data-testid": id, type: "button" } }, [
    node("span", { text }),
    gloss(glossText),
  ]);
}

function emptyNumericFix() {
  const panel = byId(FIX_PANEL_ID);
  if (!panel) return;
  panel.hidden = true;
  panel.replaceChildren();
}

function focusNumericOpener() {
  const opener = byId(FIX_OPEN_ID);
  if (!opener || cannotTakeFocus(opener)) return false;
  opener.focus({ preventScroll: true });
  return document.activeElement === opener;
}

// Opens the panel with empty boxes and the focus in the first. `onSend` gets what the boxes hold, as text
// by field name; it is for the page to check it and to send it. Opened again, the panel is left as it is.
export function openNumericFix({ spec, t, onSend }) {
  const panel = byId(FIX_PANEL_ID);
  if (!panel) return;
  if (panel.hidden || panel.children.length === 0)
    buildNumericFix(panel, spec, t, onSend);
  scrollInto(panel, { block: "nearest" });
  bringBannerBack(panel);
  const first = byId(fieldId(spec.fields[0].name));
  if (first) first.focus({ preventScroll: true });
}

// The panel is a sheet at the bottom of a small window. The danger banner must stay readable while a number
// is typed: if it was scrolled out of the window, or the sheet would sit on it, the page goes back to it.
function bringBannerBack(panel) {
  const banner = byId("danger-banner");
  if (!banner || banner.hidden) return;
  const bannerBox = banner.getBoundingClientRect?.();
  const panelBox = panel.getBoundingClientRect?.();
  if (!bannerBox || !panelBox) return;
  const apart =
    panelBox.top >= bannerBox.bottom ||
    panelBox.bottom <= bannerBox.top ||
    panelBox.left >= bannerBox.right ||
    panelBox.right <= bannerBox.left;
  if (bannerBox.top < 0 || !apart) scrollInto(banner, { block: "start" });
}

function buildNumericFix(panel, spec, t, onSend) {
  const boxes = spec.fields.map((field) => numberBox(field, t));
  const inputs = Object.fromEntries(
    spec.fields.map((field, index) => [field.name, boxes[index].input]),
  );
  const values = () =>
    Object.fromEntries(
      Object.entries(inputs).map(([name, input]) => [name, input.value]),
    );
  const preview = node("output", {
    text: spec.preview(values()),
    attrs: {
      id: "numfix-preview",
      "data-testid": "numfix-preview",
      "aria-live": "off",
    },
  });
  const message = node("p", {
    attrs: {
      id: FIX_MESSAGE_ID,
      "data-testid": FIX_MESSAGE_ID,
      class: "numfix-message",
      role: "alert",
      hidden: "",
    },
  });
  const send = panelButton(
    FIX_SEND_ID,
    t("typed.submit_change"),
    t("typed.submit_change_gloss"),
  );
  const close = panelButton(
    "numfix-close",
    t("numfix.close"),
    t("numfix.close_gloss"),
  );
  send.addEventListener("click", () => onSend(values()));
  close.addEventListener("click", closeNumericFix);
  for (const input of Object.values(inputs)) {
    input.addEventListener("input", () => {
      showNumericFixMessage("");
      preview.textContent = spec.preview(values());
    });
  }
  const body = node("div", { attrs: { class: "numfix" } }, [
    node("p", { attrs: { id: "numfix-title", class: "numfix-title" } }, [
      node("span", { text: t(spec.titleKey) }),
      gloss(t(spec.titleGlossKey)),
    ]),
    node(
      "div",
      { attrs: { class: "numfix-fields" } },
      boxes.map((box) => box.group),
    ),
    node("p", { attrs: { class: "numfix-preview" } }, [
      node("span", { text: t("numfix.preview") }),
      preview,
    ]),
    message,
    node("div", { attrs: { class: "numfix-actions" } }, [send, close]),
  ]);
  // Enter in a box sends (on a button it is the button's own press); Escape shuts the panel.
  body.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeNumericFix();
    } else if (
      event.key === "Enter" &&
      event.target &&
      event.target.localName === "input"
    ) {
      event.preventDefault();
      onSend(values());
    }
  });
  panel.replaceChildren(body);
  panel.hidden = false;
}

// Shuts the panel; a focus that was inside it goes back to the row's button, or else to the usual places.
export function closeNumericFix() {
  const panel = byId(FIX_PANEL_ID);
  if (!panel || (panel.hidden && panel.children.length === 0)) return;
  const held = document.activeElement;
  const hadFocus = held !== document.body && panel.contains(held);
  // Hidden first and emptied after, for the reason given in hideRecord.
  panel.hidden = true;
  if (hadFocus && !focusNumericOpener()) keepFocus(held);
  emptyNumericFix();
}

// One line above the buttons of the panel, in words about the number at fault (the box named gets the
// mark and the focus). An empty text takes the line and the marks down.
export function showNumericFixMessage(text, fieldName = null) {
  const message = byId(FIX_MESSAGE_ID);
  if (!message) return;
  message.textContent = text || "";
  message.hidden = !text;
  const panel = byId(FIX_PANEL_ID);
  for (const input of panel.querySelectorAll("input"))
    input.removeAttribute("aria-invalid");
  if (!text || !fieldName) return;
  const input = byId(fieldId(fieldName));
  if (!input) return;
  input.setAttribute("aria-invalid", "true");
  input.focus();
}

// The send button is off while a reply is awaited, as the typed box's is, so a double press sends once.
export function setNumericFixBusy(busy) {
  const send = byId(FIX_SEND_ID);
  if (!send) return;
  const held = document.activeElement;
  send.disabled = busy;
  keepFocus(held, [fieldId(BP_FIX.fields[0].name), "typed-input"]);
}

// The room a scrolled-to control keeps for the pinned bar is never less than the bar really is: the bar says
// how tall it is in --bar-live on the root (the style sheet's --bar-h is the larger of that and its start
// value, which holds while the bar is still being filled), and says so again whenever it is resized or
// hidden, so a larger text size or a longer line in it cannot hide a control. It is watched by its border
// box: the default, the content box, does not change when its padding does.
const BAR_HEIGHT_VAR = "--bar-live";

function writeBarHeight() {
  const bar = byId("decision-bar");
  const style = document.documentElement?.style;
  if (!bar || !style?.setProperty) return;
  style.setProperty(BAR_HEIGHT_VAR, `${bar.offsetHeight || 0}px`);
}

export function trackBarHeight() {
  const bar = byId("decision-bar");
  if (!bar) return;
  writeBarHeight();
  if (typeof ResizeObserver === "function")
    new ResizeObserver(writeBarHeight).observe(bar, { box: "border-box" });
}

// The focus goes back to a household card after the list was drawn again (its buttons are new).
export function focusHousehold(id) {
  const card = Array.from(byId("household-list").querySelectorAll("li")).find(
    (item) => item.dataset.id === id,
  );
  if (card) card.querySelector("button").focus();
}

// dangerBanner() lists the red flags first and the checks after them, one chip each; the level of each
// chip follows in the same order, so the style sheet can draw a check differently from a red sign. A level
// is written as the flag has it, and a flag without one writes nothing (it keeps the plain look).
const chipLevels = (flags) =>
  [
    ...flags.filter((flag) => flag.level === "red"),
    ...flags.filter((flag) => flag.level !== "red"),
  ].map((flag) => flag.level);

function dangerChip(quote, level) {
  const attrs = level ? { "data-level": level } : {};
  return node("li", { attrs }, together(quote));
}

const sameChip = (a, b) => a.quote === b.quote && a.level === b.level;

// The chips as the banner shows them now, in the shape dangerBanner() gives.
const drawnChips = () =>
  Array.from(byId("danger-chips").children).map((item) => ({
    quote: item.textContent,
    level: item.dataset.level,
  }));

// The banner is drawn only when what it says has changed (D5): a correction, a read-back or a save that
// leaves the flags as they were touches nothing, so a screen reader is not told the same danger twice. A
// check chip that joins a red banner is added after the chips already there and the red part is not
// redrawn. Nothing here ever removes a sign; only an empty list (a saved or dropped draft) takes it down.
export function renderDanger(flags, t) {
  const banner = byId("danger-banner");
  const model = dangerBanner(flags);
  if (model === null) {
    banner.hidden = true;
    byId("danger-chips").replaceChildren();
    return;
  }
  const levels = chipLevels(flags);
  const wanted = model.chips.map((quote, index) => ({
    quote,
    level: levels[index],
  }));
  const shown = banner.hidden ? [] : drawnChips();
  if (banner.hidden || banner.dataset.level !== model.level)
    writeBannerTexts(banner, model.level, t);
  const unchanged =
    shown.length === wanted.length &&
    wanted.every((chipModel, i) => sameChip(chipModel, shown[i]));
  if (!unchanged) {
    const grows =
      shown.length < wanted.length &&
      shown.every((chipModel, i) => sameChip(chipModel, wanted[i]));
    const list = byId("danger-chips");
    if (grows)
      list.append(...wanted.slice(shown.length).map(dangerChipFrom));
    else list.replaceChildren(...wanted.map(dangerChipFrom));
  }
  banner.hidden = false;
  // The banner is the first thing in the page, so when its chips change the rows under it move: the BP row,
  // which stands first on a small screen, must not slide under the pinned bar (the guard of the banner holds).
  if (!unchanged) revealBpButton();
}

function writeBannerTexts(banner, level, t) {
  const texts = dangerTexts(level);
  banner.dataset.level = level;
  banner.setAttribute("aria-label", t(texts.label));
  banner.querySelector("strong").textContent = t(texts.title);
  banner.querySelector(".gloss").textContent = t(texts.gloss);
  banner.querySelector('[data-i18n="danger.action"]').textContent = t(
    texts.action,
  );
}

const dangerChipFrom = ({ quote, level }) => dangerChip(quote, level);

// The parts of one saved row. Every word is one the page already has: the field label of the BP, the
// word for a correction (with its count) and the danger chip. A part the visit lacks is left out.
function savedParts(model, t) {
  const meta = (text, missing = false) =>
    node(
      "span",
      { attrs: { class: "meta" }, data: missing ? { missing: "bp" } : {} },
      together(text),
    );
  const parts = [node("span", { text: model.name }), meta(model.dateText)];
  if (model.time) parts.push(meta(model.time));
  parts.push(
    meta(`${t("field.bp")} ${model.bp || t(NONE_SAID_KEY)}`, !model.bp),
  );
  if (model.corrections > 0)
    parts.push(meta(`${t("src.correction")}: ${model.corrections}`));
  if (model.hasDanger) parts.push(chip(t("chip.danger"), "danger"));
  if (model.dangerQuote) {
    parts.push(
      node(
        "span",
        { attrs: { class: "saved-quote" } },
        together(model.dangerQuote),
      ),
    );
  }
  return parts;
}

export function renderSaved({ visits, todayIso, t }) {
  byId("saved-empty").hidden = visits.length > 0;
  const items = visits.map((visit) =>
    node(
      "li",
      {
        attrs: { "data-testid": "saved-item" },
        data: { confirmedVia: visit.confirmed_via },
      },
      savedParts(savedRowModel(visit, todayIso), t),
    ),
  );
  byId("saved-list")
    .querySelector("ul")
    .replaceChildren(...items);
}

// The words heard so far. Each kind keeps one span of its own in the page. A partial changes many times
// a second, so it is hidden from assistive technology; the final text is touched only when it grows, so
// a screen reader says each final stretch of words once and never the same sentence again.
function transcriptSpan(target, kind) {
  const found = target.querySelector(`.${kind}`);
  if (found) return found;
  const attrs =
    kind === "partial"
      ? { class: kind, "aria-hidden": "true" }
      : { class: kind };
  const created = node("span", { attrs });
  target.append(created);
  return created;
}

const setTextIfChanged = (element, text) => {
  if (element.textContent !== text) element.textContent = text;
};

export function renderTranscript({ finalText, partialText }) {
  const target = byId("transcript");
  setTextIfChanged(transcriptSpan(target, "final"), finalText || "");
  setTextIfChanged(
    transcriptSpan(target, "partial"),
    partialText ? `${finalText ? " " : ""}${partialText}` : "",
  );
}

// The timer and the waveform belong to a turn: once the visit is saved or dropped they read as at rest.
export function resetCapture() {
  byId("timer").textContent = formatTimer(0);
  drawWaveform(byId("waveform"), []);
}

export function drawWaveform(canvas, levels) {
  const context = canvas.getContext("2d");
  if (!context) return;
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = getComputedStyle(canvas).color;
  const slot = WAVE_BAR_PX + WAVE_GAP_PX;
  const first = Math.max(0, levels.length - Math.floor(canvas.width / slot));
  levels.slice(first).forEach((level, index) => {
    const height = Math.max(
      WAVE_MIN_BAR_PX,
      Math.min(1, level * WAVE_GAIN) * canvas.height,
    );
    context.fillRect(
      index * slot,
      (canvas.height - height) / 2,
      WAVE_BAR_PX,
      height,
    );
  });
}

let toastTimer = null;

// A toast that is not about the page she is looking at (an empty box, a sound that failed) is drawn at the top
// of the window, as it always was. One about the card (a failed save, a refusal) is drawn above the pinned
// bar, where she pressed Save, so that it is never drawn over the red banner at the top.
export function showToast(
  text,
  setTimeoutImpl = setTimeout,
  clearTimeoutImpl = clearTimeout,
  tone = "",
  place = "",
) {
  const toast = byId("toast");
  toast.dataset.tone = tone; // "ok" draws the calm green confirmation of a save
  if (place) toast.dataset.place = place;
  else delete toast.dataset.place;
  // the alert in the card carries the same words for a screen reader (role alert): the toast is for the eye
  if (place) toast.setAttribute("aria-hidden", "true");
  else toast.removeAttribute("aria-hidden");
  toast.textContent = text;
  toast.hidden = false;
  clearTimeoutImpl(toastTimer);
  toastTimer = setTimeoutImpl(
    () => {
      toast.hidden = true;
    },
    place ? CARD_TOAST_MS : TOAST_MS,
  );
}

// The page scrolls to the card's alert unless that would push a red banner out of the window, and then the
// alert stays below the fold. A failed save that nobody sees is the worst way for it to fail, so a failure
// that is not in her window is told in a toast above the bar, which is: below the top of the window, and
// above the pinned bar. A page without geometry (a test double) says nothing about where the alert is.
const TOAST_ABOVE_BAR = "bar";

function alertInWindow() {
  const box = byId("card-alert").getBoundingClientRect?.();
  if (!box) return true;
  const barTop = byId("decision-bar")?.getBoundingClientRect?.()?.top;
  const floor = Number.isFinite(barTop) ? barTop : globalThis.innerHeight;
  return box.top >= 0 && (!Number.isFinite(floor) || box.bottom <= floor);
}

function syncCardToast(text) {
  const toast = byId("toast");
  const isOurs = toast.dataset.place === TOAST_ABOVE_BAR && !toast.hidden;
  if (text && !alertInWindow())
    showToast(text, undefined, undefined, "", TOAST_ABOVE_BAR);
  else if (isOurs) toast.hidden = true;
}

// A failed or a refused save is written in the card too, directly above the buttons she pressed: the
// banner at the top of the page is out of sight from there. Bringing it into view is a courtesy that
// only a browser can do.
export function showCardAlert(text, tone = "warn") {
  const alert = byId("card-alert");
  alert.dataset.tone = tone;
  alert.textContent = text || "";
  alert.hidden = !text;
  syncFault();
  if (text)
    scrollKeepingDangerBanner(() => scrollInto(alert, { block: "nearest" }));
  if (text && tone === FAULT_TONE) {
    // The button that saves again wears the words the Save button has now (the markup's own are the default
    // only), and stands right below the alert (the style sheet shows it with the alert), so it is brought
    // into view too: the pinned bar must not cover it.
    wearWordsOf(byId(SAVE_RETRY_ID), byId("confirm-button"));
    scrollKeepingDangerBanner(() =>
      scrollInto(byId(SAVE_RETRY_ID), { block: "nearest" }),
    );
  }
  syncCardToast(text);
}

// ---- a fault notice and what goes with it ----
// A notice of tone "error" is a fault: the banner (the engine did not start, the link was lost, the microphone
// is blocked, a save failed) or the alert in the card. While one is up the page must not also read as all
// clear, so the body says so (data-fault) and the style sheet draws the ready dot of the status strip as a
// grey outline. The next-step buttons are shown by the style sheet from the attributes of their own notice,
// so no button can stay behind when the notice goes.
const isFault = (id) => {
  const notice = byId(id);
  return (
    Boolean(notice) && !notice.hidden && notice.dataset.tone === FAULT_TONE
  );
};

function syncFault() {
  document.body.dataset.fault = String(
    isFault("error-banner") || isFault("card-alert"),
  );
  syncErrorAction();
}

// What the button of the banner is for depends on what the banner says. A failed save is written in the
// banner and, word for word, in the card; typing is no way on from that, so there the button saves again,
// as the one in the card does. Every other fault (the engine did not start, the link was lost, the
// microphone is blocked) is got round by typing, which needs neither. The button wears the words of the
// control it leads to, so what it says is what she finds when she presses it: the Save button's, or the
// typed box's label, which asks for the change once a draft is open.
const repeatsCardFault = () =>
  isFault("card-alert") &&
  !byId("error-banner").hidden &&
  byId("error-banner").textContent === byId("card-alert").textContent;

function wearWordsOf(button, source) {
  if (!button) return;
  const hindi = source?.querySelector("span");
  const gloss = source?.querySelector(".gloss");
  if (hindi) button.querySelector("span").textContent = hindi.textContent;
  if (gloss) button.querySelector(".gloss").textContent = gloss.textContent;
}

function syncErrorAction() {
  const button = byId(ERROR_ACTION_ID);
  if (!button) return;
  const saveAgain = repeatsCardFault();
  button.dataset.next = saveAgain ? NEXT_SAVE : NEXT_TYPE;
  wearWordsOf(
    button,
    saveAgain
      ? byId("confirm-button")
      : document.querySelector('label[for="typed-input"]'),
  );
}

// Which of the two the banner's button does now; app.js acts on it.
export const errorActionIsSave = () =>
  byId(ERROR_ACTION_ID)?.dataset.next === NEXT_SAVE;

// The banner and its button stand in the work area, below the first screen once a draft is open, and a
// fault there is of no use to her out of sight. Only a fault is brought in (a warning can wait), and not
// one that the card's alert already shows her where she is. With a red flag on the screen the flag wins:
// the page stays where it is, and the fault is then told by the status strip's neutral dot alone.
function showWayOn() {
  if (errorActionIsSave()) return;
  scrollKeepingDangerBanner(() => {
    scrollInto(byId("error-banner"), { block: "nearest" });
    scrollInto(byId(ERROR_ACTION_ID), { block: "nearest" });
  });
}

// The next step of a notice about the engine or the microphone: the typed box works without either.
export function focusTypedBox() {
  const box = byId("typed-input");
  if (!box) return;
  scrollInto(box, { block: "center" });
  box.focus({ preventScroll: true });
}

// The decision bar repeats the status line in one line of its own, next to the buttons, so the instruction
// is where she is looking. It is a copy for the eye only (aria-hidden): #status stays the live region.
// The microphone's caption says the same, under the mic, where the reason for a mic that cannot be pressed
// has to be.
export function setStatusMirror(text) {
  for (const id of ["status-mirror", "mic-caption"]) {
    const mirror = byId(id);
    if (mirror) mirror.textContent = text || "";
  }
}

export function showError(text, tone = "error") {
  const banner = byId("error-banner");
  banner.dataset.tone = tone;
  banner.textContent = text || "";
  banner.hidden = !text;
  syncFault();
  if (text && tone === FAULT_TONE) showWayOn();
}

// The typed box and its button, for the mode typedBoxView() chose.
export function setTypedBox(view, t) {
  const held = document.activeElement;
  const label = document.querySelector('label[for="typed-input"]');
  label.querySelector("span").textContent = t(view.labelKey);
  label.querySelector(".gloss").textContent = t(view.labelGlossKey);
  const submit = byId("typed-submit");
  submit.querySelector("span").textContent = t(view.submitKey);
  submit.querySelector(".gloss").textContent = t(view.submitGlossKey);
  submit.disabled = view.disabled;
  byId("typed-input").placeholder = view.placeholderKey
    ? t(view.placeholderKey)
    : "";
  // the button she pressed is off while the request is out
  keepFocus(held, ["typed-input"]);
  syncErrorAction(); // the banner's button says what the box says
}

export function clearTypedBox() {
  byId("typed-input").value = "";
}

// Takes down a red message that an earlier failure left; a notice (tone "warn") stays.
export function clearError() {
  if (byId("error-banner").dataset.tone === "error") showError("");
}

// A correction is shown by briefly outlining the rows it changed (a static outline under reduced motion),
// and the first of them is brought into view, because the box she typed in is no longer next to them.
export function flashRows(fields, setTimeoutImpl = setTimeout) {
  const rows = fields.map((field) => byId(`record-${field}`)).filter(Boolean);
  for (const row of rows) {
    row.classList.add("flash");
    setTimeoutImpl(() => row.classList.remove("flash"), FLASH_MS);
  }
  revealChangedRow(rows[0]);
}

// The changed row is brought into view, and where the danger banner and the row can be seen together the
// banner is what the page is scrolled to: it is the first thing on the page, and a row just under it (the BP
// that was just fixed) is then in view beside it, instead of the page scrolling the banner out of sight to
// make room for the row. A row too far down to be seen with the banner is scrolled to, as before.
const BANNER_START_PX = 8; // where the banner stands when it is scrolled to the top of the window
const MIN_ROW_VISIBLE_PX = 64; // the least of the row that has to show beside the banner

function pinnedBarTop() {
  const bar = byId("decision-bar");
  const height = bar?.getBoundingClientRect?.().height;
  return globalThis.innerHeight - (height || 0);
}

function rowShowsBesideBanner(row) {
  const banner = byId("danger-banner");
  if (!banner || banner.hidden) return false;
  const bannerBox = banner.getBoundingClientRect?.();
  const rowBox = row.getBoundingClientRect?.();
  if (!bannerBox || !rowBox) return false;
  const rowTopThen = rowBox.top - (bannerBox.top - BANNER_START_PX);
  return rowTopThen + MIN_ROW_VISIBLE_PX <= pinnedBarTop();
}

function revealChangedRow(row) {
  if (!row) return;
  if (rowShowsBesideBanner(row))
    scrollInto(byId("danger-banner"), { block: "start" });
  else scrollInto(row, { block: "nearest" });
}

// Rows the server refused to save for being empty turn amber; their text is already "required".
export function markRowsAmber(fields) {
  for (const field of fields) {
    const row = byId(`record-${field}`);
    if (row) row.dataset.status = "amber";
  }
  syncOpenItems();
}

// Which buttons the card shows right now; the page decides, this only toggles `hidden`.
export function setControls({
  play,
  stop,
  confirm,
  correct,
  sample,
  sampleStart,
  pill,
  hint,
}) {
  const held = document.activeElement;
  byId("sample-button").hidden = !sampleStart;
  byId("readback-play").hidden = !play;
  byId("stop-button").hidden = !stop;
  byId("confirm-button").hidden = !confirm;
  byId("correct-button").hidden = !correct;
  byId("sample-correct-button").hidden = !sample;
  byId("sample-confirm-button").hidden = !sample;
  byId("sample-pill").hidden = !pill;
  const hintBox = byId("correct-hint");
  hintBox.textContent = hint || "";
  hintBox.hidden = !hint;
  keepFocus(held);
}

// The Hindi label and its English gloss follow the same state, from the same dictionary.
export function setMicButton(active, t) {
  const button = byId("mic-button");
  button.setAttribute("aria-pressed", String(active));
  button.querySelector("span").textContent = t(
    active ? "mic.stop" : "mic.start",
  );
  button.querySelector(".gloss").textContent = t(
    active ? "mic.stop_gloss" : "mic.start_gloss",
  );
}

export function setMuteToggle(muted, t) {
  const button = byId("mute-toggle");
  button.setAttribute("aria-pressed", String(muted));
  button.querySelector("span").textContent = muted
    ? t("mute.unmute")
    : t("mute.mute");
  button.querySelector(".gloss").textContent = t(
    muted ? "mute.unmute_gloss" : "mute.mute_gloss",
  );
}
