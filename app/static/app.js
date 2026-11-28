// BolDiary page controller. One immutable `model`, replaced on every change; the server is stateless
// and the browser holds the draft (C4). The read-back, confirm and correct loop is added on top.
import { createApi } from "./modules/api.js";
import { createT, loadDict } from "./modules/i18n.js";
import { STATE_TEXT_KEY, WS_ERROR_KEY, setState } from "./modules/machine.js";
import { AudioHub, MicCapture } from "./modules/mic.js";
import * as ui from "./modules/ui.js";
import { engineReadiness } from "./modules/ui.js";
import {
  formatTimer,
  mergeDanger,
  pushLevel,
  rowsFromRecord,
} from "./modules/view-model.js";
import { SttSession, wsUrl } from "./modules/ws-client.js";

const STATUS_POLL_MS = 2000;
const STATUS_POLL_MAX = 60;
const TIMER_TICK_MS = 250;
const IST = "Asia/Kolkata";
// Shown if the dictionary cannot be fetched, so the one line users wait for is never a bare key.
const FALLBACK_DICT = Object.freeze({ "status.ready": "सब कुछ तैयार है" });

const $ = (id) => document.getElementById(id);
const api = createApi();
const hub = new AudioHub();
const rawAudio = new URLSearchParams(location.search).get("raw") === "1";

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
});
const update = (patch) => {
  model = Object.freeze({ ...model, ...patch });
};

let capture = null;
let session = null;
let turnTimers = [];

const todayIso = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: IST }).format(new Date());

function go(name) {
  setState(name);
  $("status").textContent = model.t(STATE_TEXT_KEY[name]);
}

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
  ui.renderHouseholds({
    rows: model.households,
    selectedId: model.selectedId,
    doneIds,
    t: model.t,
    onSelect: onSelectHousehold,
  });
}

function renderDraft() {
  const { draft } = model;
  const rows = rowsFromRecord(draft.record, {
    t: model.t,
    todayIso: todayIso(),
    draftSource: draft.source,
  });
  ui.renderRecord({ rows, readbackText: draft.readback.text, t: model.t });
  ui.renderDanger(draft.danger, model.t);
}

function applyStatus(status) {
  update({ status });
  ui.renderEngine(status, model.t);
  const enabled = engineReadiness(status) !== "loading";
  $("sample-button").disabled = !enabled;
  $("mic-button").disabled = !enabled || !micPossible();
}

const micPossible = () =>
  Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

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
  if (
    status &&
    engineReadiness(status) === "loading" &&
    attempt < STATUS_POLL_MAX
  ) {
    setTimeout(() => pollWhileLoading(attempt + 1), STATUS_POLL_MS);
  }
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
  if (!micPossible()) ui.showError(model.t("mic.insecure"), "warn");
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
  ui.renderSaved({ visits: model.visits, todayIso: todayIso(), t: model.t });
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
  $("mic-button").addEventListener("click", onMicClick);
  $("typed-submit").addEventListener("click", onTypedSubmit);
  $("cancel-draft").addEventListener("click", onCancelDraft);
  window.addEventListener("offline", showNetwork);
  window.addEventListener("online", showNetwork);
  window.addEventListener("pagehide", releaseAudio);
  showNetwork();
}

const showNetwork = () => {
  $("net-banner").hidden = navigator.onLine !== false;
};

function onSelectHousehold(id) {
  update({ selectedId: model.selectedId === id ? null : id });
  renderHouseholdList();
  const pressed = document.querySelector(
    '#household-list button[aria-pressed="true"]',
  );
  if (pressed) pressed.focus();
  if (model.draft) {
    const { transcript, source, wordConf } = model.draft;
    makeDraft({ text: transcript, source, wordConf });
  }
}

async function makeDraft({ text, source, wordConf }) {
  go("thinking");
  try {
    const result = await api.draft({
      text,
      beneficiaryId: model.selectedId,
      wordConf,
    });
    const previous = model.draft ? model.draft.danger : [];
    update({
      draft: {
        record: result.record,
        red: result.red,
        missing: result.missing,
        readback: result.readback,
        transcript: text,
        source,
        wordConf,
        danger: mergeDanger(previous, result.record.danger_signs),
      },
    });
    renderDraft();
    ui.focusRecord();
    go("review");
  } catch (error) {
    console.warn("draft failed", error);
    go("error");
    ui.showToast(model.t("draft.fail"));
  }
}

async function onTypedSubmit() {
  hub.ensure();
  const text = $("typed-input").value.trim();
  if (!text) {
    ui.showToast(model.t("typed.empty"));
    return;
  }
  stopListening();
  update({ finalText: text, partialText: "" });
  showTranscript();
  await makeDraft({ text, source: "typed" });
}

function onCancelDraft() {
  api.cancel();
  stopListening();
  if (session) session.close();
  session = null;
  update({ draft: null, finalText: "", partialText: "", levels: [] });
  showTranscript();
  ui.hideRecord();
  ui.renderDanger([], model.t);
  go("idle");
}

function setMicActive(active) {
  const button = $("mic-button");
  button.setAttribute("aria-pressed", String(active));
  button.querySelector("span").textContent = model.t(
    active ? "mic.stop" : "mic.start",
  );
}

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
}

function ensureSession() {
  if (!session)
    session = new SttSession({ url: wsUrl(location), onEvent: onSttEvent });
  return session;
}

function onFrame(pcm, rms) {
  if (session) session.sendFrame(pcm);
  update({ levels: pushLevel(model.levels, rms) });
  ui.drawWaveform($("waveform"), model.levels);
}

async function onMicClick() {
  hub.ensure();
  if (model.listening) {
    endTurn();
    return;
  }
  ui.showError("");
  update({ finalText: "", partialText: "", levels: [], listening: true });
  showTranscript();
  setMicActive(true);
  go("listening");
  try {
    capture = new MicCapture({ hub, raw: rawAudio, onFrame });
    await capture.start();
    const info = await ensureSession().connect();
    session.startTurn("report");
    startTurnTimers(info.max_turn_s);
  } catch (error) {
    failVoiceStart(error);
  }
}

// An ended turn waits for the server's turn_end; the microphone is released at once.
function endTurn() {
  clearTurnTimers();
  if (capture) capture.stop();
  if (session) session.endTurn();
  update({ listening: false });
  setMicActive(false);
}

function stopListening() {
  clearTurnTimers();
  if (capture) capture.stop();
  if (session && model.listening) session.endTurn();
  update({ listening: false });
  setMicActive(false);
}

function releaseAudio() {
  stopListening();
  if (session) session.close();
}

const MIC_ERROR_KEY = Object.freeze({
  NotAllowedError: "mic.denied",
  NotFoundError: "mic.no_device",
  NotReadableError: "mic.busy",
  AbortError: "mic.busy",
});

function failVoiceStart(error) {
  console.warn("voice turn could not start", error);
  stopListening();
  if (error && typeof error.code === "string") {
    ui.showError(model.t(WS_ERROR_KEY[error.code] || "ws.lost"));
    go("error");
    return;
  }
  ui.showError(model.t(MIC_ERROR_KEY[error && error.name] || "mic.error"));
  go("mic-blocked");
  $("typed-input").focus();
}

function onSttEvent(event) {
  if (event.t === "partial") {
    update({ partialText: event.text });
    showTranscript();
  } else if (event.t === "final") {
    const joined = [model.finalText, event.text].filter(Boolean).join(" ");
    update({ finalText: joined, partialText: "" });
    showTranscript();
  } else if (event.t === "turn_end") {
    onTurnEnd(event);
  } else if (event.t === "error") {
    onSttError(event);
  } else if (event.t === "closed") {
    onSttClosed(event);
  }
}

function onSttError(event) {
  stopListening();
  ui.showError(model.t(WS_ERROR_KEY[event.code] || "ws.lost"));
  if (event.code === "stt_unavailable") $("typed-input").focus();
}

// No retry: a dropped socket is reported and the user taps the microphone again.
function onSttClosed(event) {
  if (event.expected || !event.midTurn) return;
  stopListening();
  go("error");
  ui.showError(model.t("ws.lost"));
}

async function onTurnEnd(event) {
  stopListening();
  const text = (event.text || "").trim();
  if (event.reason === "no_speech" || !text) {
    go("no-speech");
    ui.showToast(model.t("mic.no_speech"));
    return;
  }
  update({ finalText: text, partialText: "" });
  showTranscript();
  await makeDraft({ text, source: "voice", wordConf: event.words });
}

boot().catch((error) => {
  console.error("startup failed", error);
  go("error");
});
