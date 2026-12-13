// BolDiary page controller. One immutable `model`, replaced on every change; the server is stateless
// and the browser holds the draft (C4). A draft is read back aloud, then confirmed or corrected by
// voice, by a sample clip, by typing or by the buttons.
import { onSheetPointerDown } from "./modules/about-pointer.js";
import { swallowDoubleClicks } from "./modules/about-swallow.js";
import { renderSamples } from "./modules/about-samples.js";
import {
  closeSheet,
  focusOn,
  onBackdropClick,
  onSheetClosed,
  openSheet,
  setResult,
} from "./modules/about-sheet.js";
import { ApiError, createApi } from "./modules/api.js";
import { draftWithHousehold } from "./modules/household-select.js";
import { bindHeaderMenus } from "./modules/header-menus.js";
import { showHouseholdSummary } from "./modules/household-toggle.js";
import { createT, loadDict } from "./modules/i18n.js";
import { WS_ERROR_KEY, setState } from "./modules/machine.js";
import { AudioHub, MicCapture } from "./modules/mic.js";
import { readMuted, saveMuted, sessionStorageOf } from "./modules/mute-pref.js";
import { turnAlternatives } from "./modules/nbest.js";
import { BP_FIX } from "./modules/numeric-fix.js";
import { placePhoneTools } from "./modules/phone-tools.js";
import { Player } from "./modules/player.js";
import { mapMicError, probeMic } from "./modules/probe.js";
import {
  afterHouseholdChange,
  hasReadback,
  withoutReadback,
} from "./modules/readback-state.js";
import { applyReply as runReply } from "./modules/reply-flow.js";
import { chooseSamples, isStoryId } from "./modules/sample-picker.js";
import { flashSavedVisit } from "./modules/saved-flash.js";
import { flashSavedButton, setSavedCount } from "./modules/saved-menu.js";
import { probeSend } from "./modules/send-probe.js";
import { statusKey } from "./modules/status-line.js";
import { bindThemeToggle, storageOf } from "./modules/theme.js";
import { TurnGate } from "./modules/turn-gate.js";
import { lostTurnKey } from "./modules/turn-loss.js";
import { createTurnWatchdog } from "./modules/turn-watchdog.js";
import { typedBoxView } from "./modules/typed-box.js";
import { clearTypedHint, showTypedHint } from "./modules/typed-hint.js";
import { isHeldEnter, isSendKey } from "./modules/typed-keys.js";
import * as ui from "./modules/ui.js";
import { engineReadiness } from "./modules/ui.js";
import {
  createSaveAlert,
  createUnsavedGuard,
} from "./modules/unsaved-draft.js";
import {
  AUTO_READBACK_DELAY_MS,
  formatTimer,
  pushLevel,
  rowsFromRecord,
  sampleControls,
  voiceTurnAllowed,
} from "./modules/view-model.js";
import { SttSession, wsUrl } from "./modules/ws-client.js";
import { ClipFeeder, parseWav, toFrames } from "./modules/wav.js";

const STATUS_POLL_MS = 2000;
const STATUS_POLL_MAX = 60;
const TIMER_TICK_MS = 250;
const SAMPLE_PACE_MS = 100;
const SAMPLE_END_MS = 1500; // the server normally ends a clip turn by itself; this is the backstop
const IST = "Asia/Kolkata";
const SAMPLE_VISIT = "demo_visit_laxmi";
const SAMPLE_CORRECTION = "demo_correction_followup";
const SAMPLE_CONFIRM = "demo_confirm_haan";
// What the status line says while a save is out; the key is held here so the page and the test agree on it.
const SAVING_KEY = "save.working";
// Shown if the dictionary cannot be fetched, so the one line users wait for is never a bare key.
const FALLBACK_DICT = Object.freeze({ "status.ready": "सब कुछ तैयार है" });

const $ = (id) => document.getElementById(id);
const api = createApi();
const hub = new AudioHub();
// The classes keep these timer functions as properties and call them as methods; the native ones
// refuse that ("Illegal invocation"), so they are handed over wrapped.
const timers = Object.freeze({
  setTimeoutImpl: (...args) => setTimeout(...args),
  clearTimeoutImpl: (...args) => clearTimeout(...args),
});
const player = new Player({ hub, ...timers });
const query = new URLSearchParams(location.search);
const rawAudio = query.get("raw") === "1";
const paceMs = query.get("pace") === "0" ? 0 : SAMPLE_PACE_MS;

let model = Object.freeze({
  t: (key) => key,
  status: null,
  households: [],
  visits: [],
  selectedId: null,
  draft: null,
  finalText: "",
  partialText: "",
  levels: [],
  listening: false,
  corrections: 0,
  timeouts: 0,
});
const unsavedGuard = createUnsavedGuard(window);
let headerMenus = {}; // the two header dropdowns, by key (empty if the page has none)
const update = (patch) => {
  model = Object.freeze({ ...model, ...patch });
  unsavedGuard.sync(model.draft !== null); // a draft that is not saved yet is never closed quietly
};
// A failed save stays in the pinned bar, attached to Save, until the draft is edited, saved or dropped.
const saveAlert = createSaveAlert({
  show: () => ui.showCardAlert(model.t("save.failed"), "error"),
  clear: () => {
    ui.showCardAlert("");
    // a banner that carries the same words (the page writes none, but a stale one is no all-clear) goes too
    if ($("error-banner").textContent === model.t("save.failed")) ui.showError("");
  },
});
// The bar's notice goes wherever the failed-save alert goes: an edit, a new draft, a save or a cancel.
const clearSaveFeedback = () => {
  saveAlert.clear();
  ui.showCardAlert("");
};

let state = "booting";
let statusNote = null;
let micUsable = false;
let capture = null;
let session = null;
let feeder = null;
let turn = null; // {mode: "report"|"confirm"|"correct", sample: boolean} while a turn is open
const gate = new TurnGate(); // a turn that was abandoned while it was starting must not go on
// After the end of a turn the server's turn_end is awaited only for so long.
const turnEndWatchdog = createTurnWatchdog({
  ...timers,
  onStall: () => onTurnStalled(),
});
let turnTimers = [];
let sampleEndTimer = null;
let readbackTimer = null;
let speechRun = 0; // a newer read-back or an interrupt makes an older one stop acting
let draftSeq = 0; // a reply that comes back after the draft changed is dropped
let saving = false;
let replyPending = false; // a typed change is on its way to the server
let fixtureList = null;
let aboutOpening = 0; // counts the openings of the About sheet: a sample list that arrives late must still be for its own
const clipCache = new Map();

const todayIso = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: IST }).format(new Date());

// `note` is the text key of an error that the page knows more about than "the engine did not start".
function go(name, note = null) {
  state = name;
  statusNote = note;
  setState(name);
  renderStatusLine();
  syncControls();
}

function renderStatusLine() {
  const key = saving
    ? SAVING_KEY
    : statusKey({
        state,
        note: statusNote,
        turnMode: turn ? turn.mode : null,
        turnEnded: Boolean(turn && turn.ended),
        hasReadback: hasReadback(model.draft),
        engine: engineReadiness(model.status),
      });
  const text = model.t(key);
  $("status").textContent = text;
  ui.setStatusMirror(text);
}

// An open turn changes what the status line may ask of her, so the line is drawn again.
function setTurn(next) {
  turn = next;
  renderStatusLine();
  syncMic();
}

// While a draft is unsaved the microphone waits (an open turn keeps it as the Stop button): a press must
// never replace the draft without her saying so. The page says why, in words, under the mic.
const micHeld = () =>
  model.draft !== null && !(turn !== null && !turn.ended);

function syncMic() {
  const ready = engineReadiness(model.status) !== "loading";
  $("mic-button").disabled = !ready || !micUsable || micHeld();
}

function syncControls() {
  const { draft } = model;
  const showing = draft !== null && state !== "thinking";
  const sample = sampleControls({ draft, state });
  ui.setControls({
    play: showing && hasReadback(draft),
    stop: state === "readback",
    confirm: showing,
    correct: showing,
    sample: sample.reply,
    sampleStart: sample.start,
    pill:
      Boolean(turn && turn.sample) ||
      Boolean(draft && draft.source === "sample"),
    hint: state === "correcting" ? model.t("correct.hint") : "",
  });
  ui.setTypedBox(
    typedBoxView({ hasDraft: draft !== null, busy: replyBusy() }),
    model.t,
  );
  ui.setNumericFixBusy(replyBusy());
  syncMic();
}

// While a report is made or a typed reply is awaited, the typed box and the BP panel send nothing more.
const replyBusy = () => state === "thinking" || replyPending;

function showTranscript() {
  ui.renderTranscript({
    finalText: model.finalText,
    partialText: model.partialText,
  });
}

function renderHouseholdList() {
  const today = todayIso();
  const doneIds = new Set(
    model.visits
      .filter((v) => v.visit_date === today)
      .map((v) => v.beneficiary_id),
  );
  const dangerIds = new Set(
    model.visits
      .filter(
        (v) =>
          v.visit_date === today &&
          Array.isArray(v.danger) &&
          v.danger.length > 0,
      )
      .map((v) => v.beneficiary_id),
  );
  ui.renderHouseholds({
    rows: model.households,
    selectedId: model.selectedId,
    doneIds,
    dangerIds,
    t: model.t,
    onSelect: onSelectHousehold,
  });
  showHouseholdSummary({
    count: model.households.length,
    chosenName: selectedHousehold()?.name_hi ?? null,
  });
}

// The list of saved visits is in the header dropdown; its button carries the count.
function renderSavedList() {
  ui.renderSaved({ visits: model.visits, todayIso: todayIso(), t: model.t });
  setSavedCount(model.visits.length);
}

function renderDraft() {
  const { draft } = model;
  const rows = rowsFromRecord(draft.record, {
    t: model.t,
    todayIso: todayIso(),
    draftSource: draft.source,
  });
  ui.renderRecord({
    rows,
    readbackText: draft.readback.text,
    t: model.t,
    onFixNumber: onOpenNumericFix,
  });
  ui.renderDanger(draft.danger, model.t);
  // A draft behind the open About sheet would put the red banner under the dimmed backdrop: the sheet closes, and
  // the focus is not handed to the trigger (makeDraft puts it on the new record next).
  dismissSheet($("about-sheet"));
}

async function refreshLists() {
  const [households, visits] = await Promise.allSettled([
    api.households(),
    api.visits(),
  ]);
  update({
    households: settledValue(households, model.households),
    visits: settledValue(visits, model.visits),
  });
  renderHouseholdList();
  renderSavedList();
}

function applyStatus(status) {
  update({ status });
  ui.renderEngine(status, model.t);
  renderStatusLine();
  const enabled = engineReadiness(status) !== "loading";
  $("sample-button").disabled = !enabled;
  syncMic();
}

async function refreshStatus() {
  try {
    const status = await api.status();
    applyStatus(status);
    return status;
  } catch (error) {
    console.warn("status unavailable", error);
    applyStatus(null);
    return null;
  }
}

async function pollWhileLoading(attempt = 0) {
  const status = await refreshStatus();
  if (!status || engineReadiness(status) !== "loading") return;
  if (attempt < STATUS_POLL_MAX) {
    setTimeout(() => pollWhileLoading(attempt + 1), STATUS_POLL_MS);
    return;
  }
  // polling stops: say what to do instead of waiting
  ui.showError(model.t("status.slow"), "warn");
}

const settledValue = (result, fallback) => {
  if (result.status === "fulfilled") return result.value;
  console.warn("startup call failed", result.reason);
  return fallback;
};

async function boot() {
  const dict = await loadDict().catch((error) => {
    console.warn("dictionary unavailable", error);
    return FALLBACK_DICT;
  });
  update({ t: createT(dict, (key) => console.warn("missing text key", key)) });
  bindEvents();
  // a reload of this tab keeps the voice as she left it; a new tab starts with it on
  if (readMuted(sessionStorageOf(window))) {
    player.setMuted(true);
    ui.setMuteToggle(true, model.t);
  }
  const probe = probeMic({
    isSecureContext: window.isSecureContext,
    mediaDevices: navigator.mediaDevices,
  });
  micUsable = probe.ok;
  if (!probe.ok) ui.showError(model.t(probe.reasonKey), "warn");
  const [status, households, visits] = await Promise.allSettled([
    api.status(),
    api.households(),
    api.visits(),
  ]);
  update({
    households: settledValue(households, []),
    visits: settledValue(visits, []),
  });
  renderHouseholdList();
  renderSavedList();
  if (status.status === "rejected") {
    applyStatus(null);
    go("error");
    ui.showError(model.t("status.error"));
    return;
  }
  applyStatus(status.value);
  go("idle");
  if (engineReadiness(status.value) === "loading")
    setTimeout(() => pollWhileLoading(1), STATUS_POLL_MS);
}

function bindEvents() {
  headerMenus = bindHeaderMenus();
  $("mic-button").addEventListener("click", onMicClick);
  $("sample-button").addEventListener("click", onSampleClick);
  $("sample-correct-button").addEventListener("click", () =>
    onSampleReply(SAMPLE_CORRECTION, "correcting"),
  );
  $("sample-confirm-button").addEventListener("click", () =>
    onSampleReply(SAMPLE_CONFIRM, "awaiting-confirm"),
  );
  $("typed-submit").addEventListener("click", onTypedSubmit);
  $("typed-input").addEventListener("keydown", onTypedKeyDown);
  $("typed-input").addEventListener("input", clearTypedHint);
  $("cancel-draft").addEventListener("click", onCancelDraft);
  $("readback-play").addEventListener("click", onReadbackPlay);
  $("stop-button").addEventListener("click", onStopClick);
  $("confirm-button").addEventListener("click", onConfirmClick);
  // the next steps of the fault notices: the typed box (it needs neither engine nor microphone), and the
  // save that failed, sent again exactly as the Save button sends it
  $("error-action").addEventListener("click", onErrorActionClick);
  $("save-retry").addEventListener("click", onConfirmClick);
  $("correct-button").addEventListener("click", onCorrectClick);
  $("mute-toggle").addEventListener("click", onMuteToggle);
  $("about-open").addEventListener("click", onAboutOpen);
  $("about-close").addEventListener("click", onAboutClose);
  $("about-sheet").addEventListener("click", onAboutClick);
  $("about-sheet").addEventListener("pointerdown", onAboutPointerDown);
  $("about-sheet").addEventListener("close", onAboutClosed);
  $("about-probe").addEventListener("click", onAboutProbe);
  document.addEventListener("keydown", onKeyDown);
  window.addEventListener("offline", showNetwork);
  window.addEventListener("online", showNetwork);
  window.addEventListener("pagehide", releaseAudio);
  showNetwork();
  ui.trackBarHeight(); // the room kept for the pinned bar is its real height
}

const showNetwork = () => {
  $("net-banner").hidden = navigator.onLine !== false;
  $("offline-ok").hidden = navigator.onLine !== false; // the pill is evidence only while the browser says offline
};

function onSelectHousehold(id) {
  update({ selectedId: model.selectedId === id ? null : id });
  renderHouseholdList();
  // the list is drawn again, so the card she pressed has a new button
  ui.focusHousehold(id);
  // a tap on a card shuts the list; the focus goes to the header button (the card is not drawn any more)
  headerMenus.household?.close({ focus: true });
  if (model.draft && state !== "thinking") applyHouseholdToDraft();
}

const selectedHousehold = () =>
  model.households.find((row) => row.id === model.selectedId) || null;

// A card picked or put down while a draft exists changes only who the visit is for. The report is not
// read again, so the corrections and signs heard since stay in the record that will be saved. The old
// read-back is not said again either (it names the earlier household): she confirms or corrects from
// the card, which shows the new name.
function applyHouseholdToDraft() {
  const before = model.draft;
  const next = afterHouseholdChange(
    before,
    draftWithHousehold(before, selectedHousehold()),
  );
  // the card changed nothing: a read-back or a turn goes on undisturbed
  if (next === before) return;
  interruptSpeech();
  abandonTurn();
  draftSeq += 1; // a reply sent before the pick still carries the old household
  update({ draft: next });
  clearSaveFeedback();
  renderDraft();
  go("review");
}

// A new report starts a new draft, with the household that is picked when it is made.
async function makeDraft({ text, source, wordConf, alternatives }) {
  clearTypedHint(); // a report is on its way: "write something first" no longer applies
  interruptSpeech();
  abandonTurn();
  draftSeq += 1;
  const seq = draftSeq;
  const asked = model.selectedId;
  go("thinking");
  try {
    const result = await api.draftEarly({
      text,
      beneficiaryId: asked,
      wordConf,
      alternatives,
    });
    if (seq !== draftSeq) return;
    const made = {
      record: result.record,
      red: result.red,
      missing: result.missing,
      readback: result.readback,
      transcript: text,
      source,
      wordConf,
      danger: result.record.danger_signs,
    };
    update({
      // a card tapped while the report was being made is applied to it now, and the sentence made for
      // the household asked about then is dropped
      draft:
        model.selectedId === asked
          ? made
          : afterHouseholdChange(
              made,
              draftWithHousehold(made, selectedHousehold()),
            ),
      corrections: 0,
      timeouts: 0,
    });
    clearSaveFeedback();
    // a red message from an earlier failure is not true of this draft, and
    // the report is a draft now: the box is for the next change
    ui.clearError();
    ui.clearTypedBox();
    ui.closeNumericFix(); // the panel of the record before is not for this one
    renderDraft();
    ui.focusRecord();
    go("review");
    if (hasReadback(model.draft))
      readbackTimer = setTimeout(runReadback, AUTO_READBACK_DELAY_MS);
  } catch (error) {
    if (seq !== draftSeq) return;
    console.warn("draft failed", error);
    go("error", "draft.fail"); // the status line says it; a toast would say it twice
  }
}

// ---- read-back ----

function interruptSpeech() {
  clearTimeout(readbackTimer);
  speechRun += 1;
  player.stop();
}

// Speaks one {text, url} item in the "readback" state. False when something newer took over.
async function speak(item) {
  speechRun += 1;
  const run = speechRun;
  go("readback");
  try {
    await player.play(item);
  } catch (error) {
    if (run === speechRun) {
      console.warn("read-back could not be spoken", error);
      ui.showToast(model.t("tts.degraded"));
    }
  }
  return run === speechRun;
}

async function runReadback() {
  clearTimeout(readbackTimer);
  const { draft } = model;
  if (!hasReadback(draft)) return;
  const seq = draftSeq;
  if ((await speak(draft.readback)) && seq === draftSeq) backToAwaiting();
}

function backToAwaiting() {
  if (!model.draft) return;
  go("awaiting-confirm");
  maybeOpenConfirmTurn();
}

// Only a spoken report is confirmed by voice; typed and sample drafts use the buttons (or the sample
// buttons). After 3 corrections or 2 silent turns the buttons take over.
function maybeOpenConfirmTurn() {
  const { draft } = model;
  if (!draft || draft.source !== "voice" || !voiceTurnAllowed(model)) return;
  openLiveTurn("confirm");
}

function onReadbackPlay() {
  hub.ensure();
  if (!model.draft) return;
  interruptSpeech();
  abandonTurn();
  runReadback();
}

function onStopClick() {
  hub.ensure();
  player.stop();
}

function onKeyDown(event) {
  if ($("about-sheet").open) return; // Esc closes the sheet; it must not also stop a read-back
  if (event.key === "Escape" && state === "readback") player.stop();
}

// ---- About sheet: all of this runs on a click, none of it at boot ----

function clearAboutResult() {
  const line = $("about-result");
  line.textContent = "";
  line.removeAttribute("data-kind");
}

function onAboutOpen() {
  aboutOpening += 1;
  clearAboutResult();
  openSheet($("about-sheet"), $("about-open"));
  fillSamples();
}

// The states in which the sample tile is usable and no visit is in progress. The page never returns to idle after a
// save, a turn that heard nothing or an error, yet the tile works there; listening, thinking, review, readback,
// awaiting-confirm and correcting are a visit in progress, and "booting" and "reconnecting" are not ready.
// "mic-blocked" is reachable (failTurnStart goes there when the microphone is refused) and the tile is the way on.
const PICKABLE_STATES = new Set(["idle", "saved", "no-speech", "mic-blocked", "error"]);

// The picker is offered (at open, when the list arrives, and on a pick) only while the tile could start a sample:
// its button is enabled, no draft is open, no turn is open and the page is in one of the states above.
const canPickSample = () =>
  !$("sample-button").disabled &&
  model.draft === null &&
  turn === null &&
  PICKABLE_STATES.has(state);

// Fills the collapsed picker from the fixture list the sample clips already use (fetched once, never at boot).
async function fillSamples() {
  const box = $("about-samples");
  if (!canPickSample()) {
    box.hidden = true;
    return;
  }
  const opening = aboutOpening;
  if (!fixtureList) fixtureList = api.fixtures();
  const asked = fixtureList;
  let list;
  try {
    list = await asked;
  } catch (error) {
    if (fixtureList === asked) fixtureList = null; // the next open asks again
    console.warn("sample list could not be loaded", error);
    box.hidden = true;
    return;
  }
  if (aboutOpening !== opening || !$("about-sheet").open) return; // closed, or opened again, while the list was loading
  if (!canPickSample()) {
    box.hidden = true; // a turn or a draft began while the list was loading
    return;
  }
  const samples = chooseSamples(list);
  if (samples.length === 0) {
    box.hidden = true;
    return;
  }
  renderSamples(box.querySelector("ul"), samples, onPickSample);
  box.open = false;
  box.hidden = false;
}

// A pick closes the sheet first (the focus goes back to the trigger), then plays that clip like the tile does.
async function onPickSample(id) {
  if (!canPickSample()) return;
  swallowDoubleClicks(document); // the second click of a double tap must not reach what lies under the button
  closeSheet($("about-sheet"));
  await onSampleClick(id);
}

function onAboutClose() {
  swallowDoubleClicks(document);
  closeSheet($("about-sheet"));
}

function onAboutClick(event) {
  // The second click of a double click on the backdrop would land on the page under the pointer.
  if (onBackdropClick(event, $("about-sheet"))) swallowDoubleClicks(document);
}

function onAboutPointerDown(event) {
  onSheetPointerDown(event, $("about-sheet"));
}

// Closes an open sheet WITHOUT handing the focus to the trigger: a draft closes it while the page puts the focus
// on the new record, and the browser's own focus restore must not be followed by the page's.
function dismissSheet(dialog) {
  if (dialog.open) dialog.close();
}

// The `close` event is a task of its own: after a draft closed the sheet the focus is on the new record by now, and
// it stays there. The trigger gets the focus only when nothing else holds it: nothing, the body, or the sheet itself.
function onAboutClosed() {
  const held = document.activeElement;
  const sheet = $("about-sheet");
  if (!held || held === document.body || held === sheet || sheet.contains(held)) onSheetClosed($("about-open"));
}

// Sends the one test request (modules/send-probe.js) and says what the browser's own policy did to it.
async function onAboutProbe() {
  const button = $("about-probe");
  clearAboutResult();
  button.disabled = true;
  try {
    const r = await probeSend({
      doc: document,
      fetchImpl: (u, o) => fetch(u, o),
      setTimer: (f, ms) => setTimeout(f, ms),
      clearTimer: (h) => clearTimeout(h),
    });
    const hindi = r.blocked
      ? `${model.t("about.blocked")} (${r.directive})`
      : model.t("about.not_blocked");
    const english = r.blocked ? model.t("about.blocked_gloss") : model.t("about.not_blocked_gloss");
    const line = $("about-result");
    setResult(line, hindi, english, r.blocked ? "blocked" : "open");
    if (typeof line.scrollIntoView === "function") line.scrollIntoView({ block: "nearest" }); // the last line of a scrolling sheet
  } finally {
    button.disabled = false;
    if ($("about-sheet").open) focusOn(button); // the disabled button let go of the focus: take it back
  }
}

function onMuteToggle() {
  hub.ensure();
  const muted = !player.muted;
  player.setMuted(muted);
  ui.setMuteToggle(muted, model.t);
  saveMuted(sessionStorageOf(window), muted);
}

// ---- typed ----

async function onTypedSubmit() {
  hub.ensure();
  const text = $("typed-input").value.trim();
  if (!text) {
    ui.showToast(model.t("typed.empty"));
    showTypedHint(); // the toast goes after a few seconds; the hint stays until she types
    return;
  }
  clearTypedHint();
  if (model.draft) {
    await onTypedReply(text);
    return;
  }
  abandonTurn();
  update({ finalText: text, partialText: "" });
  showTranscript();
  await makeDraft({ text, source: "typed" });
}

// Enter sends like the button, but only while the button would work: it is off while a reply is awaited.
function onTypedKeyDown(event) {
  if (isHeldEnter(event)) event.preventDefault(); // a held key sends once: its repeats add no new lines
  if (!isSendKey(event)) return;
  event.preventDefault();
  if (!$("typed-submit").disabled) onTypedSubmit();
}

const onTypedReply = (text) => sendReply(text, { onReply: ui.clearTypedBox });

// Sends one change to the server as a reply and applies the answer: the typed box and the BP panel both
// end here. `onReply` runs when the answer is in and the draft is still the one it was sent for, before
// the answer is applied. Nothing is cleared here: a half-typed box stays as it is unless `onReply` clears it.
async function sendReply(text, { onReply = () => {}, io = replyIo } = {}) {
  const { draft } = model;
  const sentWhile = state;
  interruptSpeech();
  abandonTurn();
  const seq = draftSeq;
  // the button is off while the reply is awaited, not while it is spoken
  setReplyPending(true);
  try {
    const reply = await api.replyEarly({
      text,
      record: draft.record,
      state: sentWhile,
    });
    setReplyPending(false);
    if (seq !== draftSeq) return;
    onReply(reply);
    await runReply(reply, "button", io);
  } catch (error) {
    setReplyPending(false);
    if (seq !== draftSeq) return;
    console.warn("reply failed", error);
    ui.showToast(model.t("draft.fail"));
    backToAwaiting();
  }
}

function setReplyPending(pending) {
  replyPending = pending;
  syncControls();
}

// ---- the BP panel: two numbers, sent as the text the typed box would send ----

// Opening it is the same as starting to type a change: nothing is spoken or heard while she writes. A
// read-back that was playing, or a spoken change that was awaited, leaves the page waiting for her.
function onOpenNumericFix() {
  hub.ensure();
  if (!model.draft) return;
  interruptSpeech();
  abandonTurn();
  if (state === "readback" || state === "correcting") go("awaiting-confirm");
  ui.openNumericFix({ spec: BP_FIX, t: model.t, onSend: onNumericSend });
}

async function onNumericSend(values) {
  hub.ensure();
  if (!model.draft || replyBusy()) return;
  const result = BP_FIX.validate(values);
  if (!result.ok) {
    ui.showNumericFixMessage(
      model.t(result.messageKey, result.params),
      result.field,
    );
    return;
  }
  await sendReply(result.text, { onReply: onNumericReply, io: numericIo });
}

// A fix that was taken closes the panel; anything else is said in the panel and the numbers stay.
function onNumericReply(reply) {
  if (reply.command.kind === "patch") ui.closeNumericFix();
  else ui.showNumericFixMessage(model.t("numfix.refused"));
}

// ---- replies: voice, sample and typed all end here ----

// What each step of a reply does to the page; the order of the steps lives in modules/reply-flow.js.
const replyIo = {
  getDraft: () => model.draft,
  seq: () => draftSeq,
  adopt(draft, { counted }) {
    // A counted fix makes the sentence read back before it untrue of the card: it is dropped, never
    // replayed, and the spoken answer to the fix has already said what changed.
    update({
      draft: counted ? withoutReadback(draft) : draft,
      ...(counted ? { corrections: model.corrections + 1 } : {}),
    });
    clearSaveFeedback(); // an edit: this is no longer the draft that failed to save
    renderDraft();
  },
  flash: (fields) => ui.flashRows(fields),
  speak,
  toast: (key) => ui.showToast(model.t(key)),
  stopSpeech: () => player.stop(),
  save: (via) => saveVisit(via),
  backToAwaiting,
};
const applyReply = (reply, via) => runReply(reply, via, replyIo);
// A refusal of a BP fix is said in the panel, in words about the BP. The toast that every other reply
// gets for a refusal (field.required, correct.unclear) would be the wrong words for it.
const numericIo = { ...replyIo, toast: () => {} };

async function saveVisit(via) {
  const { draft } = model;
  if (!draft || saving) return;
  saving = true;
  interruptSpeech();
  abandonTurn();
  renderStatusLine(); // the line says it is being saved until the answer is in
  let created;
  try {
    created = await api.confirm({
      record: draft.record,
      via,
      corrections: model.corrections,
    });
  } catch (error) {
    saving = false;
    // a refusal after Cancel finds no draft and draws nothing else, so the saving line must be taken down here
    renderStatusLine();
    failSave(error);
    return;
  }
  saving = false;
  finishSave(created); // draws the status line through go("saved")
}

function failSave(error) {
  console.warn("save failed", error);
  if (error instanceof ApiError && error.code === "missing_required") {
    ui.markRowsAmber(error.fields);
    ui.showCardAlert(model.t("field.required"), "warn");
    backToAwaiting();
    return;
  }
  saveAlert.fail(); // a toast fades while the draft exists only on this screen
  go("review");
}

// `created` is what the server answered to the save: the id of the visit that was just made.
function finishSave(created) {
  const saved = model.draft?.record?.beneficiary?.value;
  draftSeq += 1;
  clearSaveFeedback();
  if (session) session.close();
  session = null;
  update({
    draft: null,
    selectedId: null,
    finalText: "",
    partialText: "",
    levels: [],
    corrections: 0,
    timeouts: 0,
  });
  syncMic(); // free again, so the focus can return to it
  showTranscript();
  ui.resetCapture();
  ui.hideRecord();
  ui.renderDanger([], model.t);
  ui.clearTypedBox();
  go("saved");
  ui.revealHouseholds();
  // who was saved is told with it, so the confirmation never repeats the footer's "saved" word for word
  const said = model.t("save.done");
  ui.showToast(saved?.name ? `${said}: ${saved.name}` : said, undefined, undefined, "ok");
  refreshLists().then(() => {
    flashSavedButton(); // the dropdown may be shut: its button says where the visit went
    flashSavedVisit({ householdId: saved?.id, visitId: created?.id });
  });
}

function onConfirmClick() {
  hub.ensure();
  saveVisit("button");
}

// The button of the banner: the typed box for the engine, the link and the microphone, and the save that
// failed for the banner that repeats it (ui.js decides which, and writes it on the button).
function onErrorActionClick() {
  if (ui.errorActionIsSave()) onConfirmClick();
  else ui.focusTypedBox();
}

function onCorrectClick() {
  hub.ensure();
  if (!model.draft) return;
  interruptSpeech();
  abandonTurn();
  go("correcting");
  openLiveTurn("correct");
}

function onCancelDraft() {
  api.cancel();
  interruptSpeech();
  abandonTurn();
  draftSeq += 1;
  clearSaveFeedback();
  if (session) session.close();
  session = null;
  update({
    draft: null,
    finalText: "",
    partialText: "",
    levels: [],
    corrections: 0,
    timeouts: 0,
  });
  syncMic(); // free again, so the focus can return to it
  showTranscript();
  ui.resetCapture();
  ui.hideRecord();
  ui.renderDanger([], model.t);
  ui.clearTypedBox();
  go("idle");
}

// ---- turns: one at a time, over the live microphone or a sample clip ----

function startTurnTimers(maxTurnS) {
  const startedAt = Date.now();
  const tick = setInterval(() => {
    $("timer").textContent = formatTimer(Date.now() - startedAt);
  }, TIMER_TICK_MS);
  const limit = setTimeout(endTurn, maxTurnS * 1000);
  turnTimers = [() => clearInterval(tick), () => clearTimeout(limit)];
}

function clearTurnTimers() {
  turnTimers.forEach((cancel) => cancel());
  turnTimers = [];
  clearTimeout(sampleEndTimer);
}

function ensureSession() {
  if (!session)
    session = new SttSession({
      url: wsUrl(location),
      onEvent: onSttEvent,
      ...timers,
    });
  return session;
}

function onFrame(pcm, rms) {
  if (session) session.sendFrame(pcm);
  showLevel(rms);
}

function showLevel(rms) {
  update({ levels: pushLevel(model.levels, rms) });
  ui.drawWaveform($("waveform"), model.levels);
}

// Asks the server to end the turn and releases the microphone at once; turn_end follows. Until it does
// the page says it is working (a report is "thinking"; a reply keeps the state it is sent in), and
// gives the turn up if the server never answers.
function endTurn() {
  clearTurnTimers();
  if (capture) capture.stop();
  if (session) session.endTurn();
  update({ listening: false });
  ui.setMicButton(false, model.t);
  if (!turn) return;
  setTurn({ ...turn, ended: true });
  if (turn.mode === "report") go("thinking");
  turnEndWatchdog.arm();
}

// No turn_end came: the turn is dropped, with its socket, and she is told what to do.
function onTurnStalled() {
  if (!turn) return;
  const { mode } = turn;
  abandonTurn();
  lostTurn(mode, "stalled");
}

// The turn is over (or never got going): nothing keeps listening or feeding.
function finishTurn() {
  clearTurnTimers();
  turnEndWatchdog.disarm();
  gate.finish();
  if (feeder) feeder.abort();
  feeder = null;
  if (capture) capture.stop();
  capture = null;
  setTurn(null);
  update({ listening: false });
  ui.setMicButton(false, model.t);
}

// Drops a turn that is still open, together with its socket, so the server frees the slot.
function abandonTurn() {
  gate.abandon();
  const wasOpen = turn !== null;
  finishTurn();
  if (wasOpen && session) session.close();
}

// A press before the turn has opened (the permission prompt, the socket) cancels it: the microphone
// is released as soon as it is granted and nothing starts behind a button that says idle.
function cancelStartingTurn() {
  abandonTurn();
  go(model.draft ? "awaiting-confirm" : "idle");
}

async function onMicClick() {
  hub.ensure();
  const press = gate.pressAction(model.listening);
  if (press === "abandon") {
    cancelStartingTurn();
    return;
  }
  if (press === "end") {
    endTurn();
    return;
  }
  ui.showError("");
  interruptSpeech();
  abandonTurn();
  update({ finalText: "", partialText: "", levels: [] });
  showTranscript();
  go("listening");
  await openLiveTurn("report");
}

async function openLiveTurn(mode) {
  const token = gate.begin();
  setTurn({ mode, sample: false });
  update({ listening: true });
  ui.setMicButton(true, model.t);
  const mine = new MicCapture({ hub, raw: rawAudio, onFrame });
  capture = mine;
  try {
    await mine.start();
    const info = await ensureSession().connect();
    if (!gate.opened(token)) {
      mine.stop();
      return;
    }
    session.startTurn(mode);
    startTurnTimers(info.max_turn_s);
  } catch (error) {
    mine.stop();
    if (!gate.isCurrent(token)) return;
    failTurnStart(mode, error);
  }
}

function failTurnStart(mode, error) {
  console.warn("voice turn could not start", error);
  abandonTurn();
  if (error && typeof error.code === "string") {
    const key = lostTurnKey(mode, error.code);
    ui.showError(model.t(key));
    if (mode === "report") go("error", key);
    if (error.code === "stt_unavailable") $("typed-input").focus();
    return;
  }
  const mapped = mapMicError(error);
  if (mode === "report") {
    ui.showError(model.t(mapped.key));
    go(mapped.state);
  } else {
    ui.showToast(model.t(mapped.key));
  }
  $("typed-input").focus();
}

function onSttEvent(event) {
  if (event.t === "partial" || event.t === "final") {
    onTranscriptEvent(event);
  } else if (event.t === "turn_end") {
    onTurnEnd(event);
  } else if (event.t === "error") {
    onSttError(event);
  } else if (event.t === "closed") {
    onSttClosed(event);
  }
}

// Only a report shows its words as they arrive; a reply turn is short and its text is not shown.
function onTranscriptEvent(event) {
  if (!turn || turn.mode !== "report") return;
  if (event.t === "partial") {
    update({ partialText: event.text });
  } else {
    const joined = [model.finalText, event.text].filter(Boolean).join(" ");
    update({ finalText: joined, partialText: "" });
  }
  showTranscript();
}

function lostTurn(mode, code) {
  const key = lostTurnKey(mode, code);
  if (mode === "report") {
    ui.showError(model.t(key));
    go("error", key);
    return;
  }
  ui.showToast(model.t(key));
  if (model.draft) go("awaiting-confirm");
}

function onSttError(event) {
  const mode = turn ? turn.mode : null;
  finishTurn();
  if (mode === null) {
    ui.showError(model.t(WS_ERROR_KEY[event.code] || "ws.lost"));
  } else {
    lostTurn(mode, event.code);
  }
  if (event.code === "stt_unavailable") $("typed-input").focus();
}

// No retry: a dropped socket is reported and the user taps the microphone again.
function onSttClosed(event) {
  // with no open turn an error has already said it
  if (event.expected || !event.midTurn || !turn) return;
  const { mode } = turn;
  finishTurn();
  lostTurn(mode, "closed");
}

async function onTurnEnd(event) {
  if (!turn) return;
  const { mode, sample } = turn;
  finishTurn();
  if (mode === "report") await onReportTurnEnd(event, sample);
  else await onReplyTurnEnd(event, mode, sample);
}

async function onReportTurnEnd(event, sample) {
  const text = (event.text || "").trim();
  if (event.reason === "no_speech" || !text) {
    go("no-speech"); // the status line and the mic caption say it
    return;
  }
  update({ finalText: text, partialText: "" });
  showTranscript();
  await makeDraft({
    text,
    source: sample ? "sample" : "voice",
    wordConf: event.words,
    alternatives: turnAlternatives(event, sample),
  });
}

async function onReplyTurnEnd(event, mode, sample) {
  const { draft } = model;
  if (!draft) return;
  const text = (event.text || "").trim();
  if (event.reason === "no_speech" || !text) {
    onSilentReplyTurn(mode);
    return;
  }
  const seq = draftSeq;
  const sentWhile = state;
  try {
    const reply = await api.replyEarly({
      text,
      record: draft.record,
      state: sentWhile,
      wordConf: event.words,
      alternatives: turnAlternatives(event, sample),
    });
    if (seq !== draftSeq) return;
    await applyReply(reply, "voice");
  } catch (error) {
    if (seq !== draftSeq) return;
    console.warn("reply failed", error);
    ui.showToast(model.t("draft.fail"));
    backToAwaiting();
  }
}

// Silence while waiting for a yes counts against the voice loop; after the second the buttons stay.
function onSilentReplyTurn(mode) {
  if (mode === "correct") {
    ui.showToast(model.t("mic.no_speech"));
    backToAwaiting();
    return;
  }
  update({ timeouts: model.timeouts + 1 });
  if (voiceTurnAllowed(model)) ui.showToast(model.t("confirm.prompt"));
  backToAwaiting();
}

function releaseAudio() {
  interruptSpeech();
  abandonTurn();
  if (session) session.close();
}

// ---- sample clips: the same socket and the same loop, with a recording instead of a microphone ----

function loadClip(id) {
  if (!clipCache.has(id)) {
    clipCache.set(
      id,
      fetchClip(id).catch((error) => {
        clipCache.delete(id);
        throw error;
      }),
    );
  }
  return clipCache.get(id);
}

async function fetchClip(id) {
  if (!fixtureList) fixtureList = api.fixtures();
  const meta = (
    await fixtureList.catch((error) => {
      fixtureList = null;
      throw error;
    })
  ).find((clip) => clip.id === id);
  if (!meta) throw new Error(`no sample clip named ${id}`);
  const response = await fetch(`/fixtures/audio/${id}.wav`);
  if (!response.ok)
    throw new Error(`sample clip ${id}: HTTP ${response.status}`);
  const frames = toFrames(parseWav(await response.arrayBuffer()));
  return { mode: meta.mode, frames };
}

function frameRms(pcm) {
  const samples = new Int16Array(pcm);
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.sqrt(sum / samples.length) / 32768;
}

function sendClipFrame(pcm) {
  const accepted = session ? session.sendFrame(pcm) : false;
  if (accepted) showLevel(frameRms(pcm));
  return accepted;
}

async function startClipTurn(clipId) {
  const token = gate.begin();
  try {
    const clip = await loadClip(clipId);
    const info = await ensureSession().connect();
    if (!gate.opened(token)) return;
    setTurn({ mode: clip.mode, sample: true });
    update({ levels: [] });
    syncControls();
    session.startTurn(clip.mode);
    startTurnTimers(info.max_turn_s);
    const mine = new ClipFeeder({ sendFrame: sendClipFrame, paceMs, ...timers });
    feeder = mine;
    mine.feed(clip.frames).then(() => {
      if (feeder !== mine) return;
      sampleEndTimer = setTimeout(endTurn, SAMPLE_END_MS);
    });
  } catch (error) {
    if (!gate.isCurrent(token)) return;
    console.warn("sample clip could not be played", error);
    abandonTurn();
    if (error && error.code === "stt_unavailable") {
      ui.showError(model.t(WS_ERROR_KEY.stt_unavailable));
      $("typed-input").focus();
    } else {
      ui.showToast(model.t("draft.fail"));
    }
    if (!model.draft) go("error");
  }
}

async function onSampleClick(arg) {
  // the tile's listener passes an Event: only a story id picks another clip
  const id = typeof arg === "string" && isStoryId(arg) ? arg : SAMPLE_VISIT;
  hub.ensure();
  if (micUsable) ui.showError(""); // the "no microphone here" notice stays
  interruptSpeech();
  abandonTurn();
  update({ finalText: "", partialText: "", levels: [] });
  showTranscript();
  go("listening");
  await startClipTurn(id);
}

async function onSampleReply(clipId, nextState) {
  hub.ensure();
  if (!model.draft) return;
  interruptSpeech();
  abandonTurn();
  go(nextState);
  await startClipTurn(clipId);
}

placePhoneTools();
// the dark-mode switch works from the first moment, even before the dictionary arrives
bindThemeToggle(
  $("theme-toggle"),
  document.documentElement,
  storageOf(window),
);
boot().catch((error) => {
  console.error("startup failed", error);
  go("error");
});
