// Runs the real app.js against the markup of index.html in a fake DOM, with a fake clock, fake network,
// fake sockets and a fake audio context. Only the browser is replaced; every module is the real one.
import { readFileSync } from "node:fs";
import { FakeDocument, fakeWindow } from "./fake-dom.mjs";
import {
  FakeAudioContext,
  FakeClock,
  FakeSocket,
  FakeSpeech,
  FakeUtterance,
  fakeFetch,
  tick,
} from "./fakes.mjs";

const STATIC = new URL("../../../app/static/", import.meta.url);
const read = (path) => readFileSync(new URL(path, STATIC), "utf8");
export const HINDI = JSON.parse(read("i18n/hi.json"));
const INDEX_HTML = read("index.html");

export const HOUSEHOLDS = Object.freeze([
  { id: "B03", name_hi: "लक्ष्मी देवी", name_en: "Laxmi Devi", category: "antenatal", village: "ढाणी", is_demo: true, due_days: 0 },
  { id: "B07", name_hi: "सुनीता देवी", name_en: "Sunita Devi", category: "newborn", village: "ढाणी", is_demo: true, due_days: 1 },
]);
export const READY_STATUS = Object.freeze({
  stt: { state: "ready" },
  tts: { state: "ready" },
  models: { loaded: 2, total: 2 },
  cloud: { key_set: false },
});

export const LOCAL_HINDI_VOICE = Object.freeze({ name: "हिन्दी (स्थानीय)", lang: "hi-IN", localService: true });

const GLOBALS = [
  "document",
  "window",
  "location",
  "navigator",
  "fetch",
  "setTimeout",
  "clearTimeout",
  "setInterval",
  "clearInterval",
  "AudioContext",
  "WebSocket",
  "speechSynthesis",
  "SpeechSynthesisUtterance",
];
let loads = 0;

const field = (value, extra = {}) => ({ value, source_quote: null, uncertain: false, origin: "speech", ...extra });

// A record in the shape /api/extract returns; `overrides` replace whole fields.
export function recordOf(overrides = {}) {
  return {
    transcript: "रिपोर्ट",
    visit_type: field(null),
    beneficiary: field(null),
    visit_date: field(null),
    bp: field({ sys: 150, dia: 100 }, { source_quote: "एक सौ पचास बटा सौ" }),
    weight_kg: field(null),
    temperature: field(null),
    hb_g_dl: field(null),
    ifa_given: field(null),
    referral_to: field(null),
    follow_up_date: field(null),
    symptoms: [],
    danger_signs: [],
    ...overrides,
  };
}

export const RED_SIGN = Object.freeze({
  code: "ANC_HIGH_BP",
  level: "red",
  source_quote: "एक सौ पचास बटा सौ",
  sources: ["rule"],
});

// A 16 kHz mono PCM16 WAV of silence, as long as `samples` samples.
export function silentWav(samples = 1600) {
  const buffer = new ArrayBuffer(44 + samples * 2);
  const view = new DataView(buffer);
  const ascii = (offset, text) => [...text].forEach((ch, i) => view.setUint8(offset + i, ch.charCodeAt(0)));
  ascii(0, "RIFF");
  view.setUint32(4, buffer.byteLength - 8, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true);
  view.setUint32(28, 32000, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ascii(36, "data");
  view.setUint32(40, samples * 2, true);
  return buffer;
}

const jsonRoute = (json) => ({ json });

export function defaultRoutes() {
  return {
    "GET /static/i18n/hi.json": jsonRoute(HINDI),
    "GET /api/status": jsonRoute(READY_STATUS),
    "GET /api/beneficiaries": jsonRoute(HOUSEHOLDS),
    "GET /api/visits": jsonRoute([]),
    "GET /api/fixtures": jsonRoute([
      { id: "demo_visit_laxmi", mode: "report" },
      { id: "demo_correction_followup", mode: "correct" },
      { id: "demo_confirm_haan", mode: "confirm" },
    ]),
    "GET /fixtures/audio/demo_visit_laxmi.wav": { bytes: silentWav() },
    "GET /fixtures/audio/demo_correction_followup.wav": { bytes: silentWav() },
    "GET /fixtures/audio/demo_confirm_haan.wav": { bytes: silentWav() },
    "GET /tts/k1.wav": { bytes: new ArrayBuffer(16) },
  };
}

// Starts the page. `routes` add to or replace the default network answers; `search` is the query string;
// `storage`, when given, is the window's sessionStorage from the first moment (the window has none otherwise).
export async function startApp({ routes = {}, search = "?pace=0", secure = false, storage = null } = {}) {
  const saved = Object.fromEntries(GLOBALS.map((name) => [name, Object.getOwnPropertyDescriptor(globalThis, name)]));
  const set = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  const clock = new FakeClock();
  const doc = new FakeDocument(INDEX_HTML);
  const win = fakeWindow();
  win.isSecureContext = secure;
  if (storage) win.sessionStorage = storage;
  const net = fakeFetch({ ...defaultRoutes(), ...routes });
  const warnings = [];
  const realWarn = console.warn;
  console.warn = (...args) => warnings.push(args.map(String).join(" "));
  const intervalTimers = new Map();
  let intervals = 0;
  FakeAudioContext.reset();
  FakeSocket.reset();
  set("document", doc);
  set("window", win);
  set("location", { search, protocol: "http:", host: "localhost:3000" });
  const noMic = () => Promise.reject(new DOMException("no microphone in this test", "NotFoundError"));
  set("navigator", { onLine: true, mediaDevices: secure ? { getUserMedia: noMic } : undefined });
  set("fetch", net);
  set("setTimeout", clock.setTimeout);
  set("clearTimeout", clock.clearTimeout);
  // an interval is a re-armed fake timer, so it ticks only when a test advances the clock
  set("setInterval", (fn, ms) => {
    intervals += 1;
    const id = intervals;
    const arm = () =>
      intervalTimers.set(
        id,
        clock.setTimeout(() => {
          fn();
          if (intervalTimers.has(id)) arm();
        }, ms),
      );
    arm();
    return id;
  });
  set("clearInterval", (id) => {
    clock.clearTimeout(intervalTimers.get(id));
    intervalTimers.delete(id);
  });
  set("AudioContext", FakeAudioContext);
  set("WebSocket", FakeSocket);
  const speech = new FakeSpeech([LOCAL_HINDI_VOICE]);
  set("speechSynthesis", speech);
  set("SpeechSynthesisUtterance", FakeUtterance);
  const states = [];
  const statusLine = doc.getElementById("status");
  statusLine.dataset = new Proxy(statusLine.dataset, {
    set(target, key, value) {
      if (key === "state") states.push(value);
      target[key] = value;
      return true;
    },
  });

  loads += 1;
  await import(`${new URL("app.js", STATIC).href}?load=${loads}`);
  await tick();

  const byId = (id) => doc.getElementById(id);
  const app = {
    doc,
    clock,
    net,
    warnings,
    speech,
    states,
    byId,
    text: (id) => byId(id).textContent,
    visible: (id) => !byId(id).isGone,
    state: () => byId("status").dataset.state,
    status: () => byId("status").textContent,
    focusedId: () => doc.activeElement.id || doc.activeElement.localName,
    // lets every pending promise run, with the fake clock moved on by `ms`
    async settle(ms = 0) {
      await tick();
      if (ms > 0) clock.advance(ms);
      await tick();
    },
    async click(id) {
      byId(id).click();
      await app.settle();
    },
    type(id, value) {
      byId(id).value = value;
    },
    async pickHousehold(id) {
      const item = doc.querySelectorAll("li").find((li) => li.dataset.id === id);
      item.querySelector("button").click();
      await app.settle();
    },
    press(key) {
      doc.fire("keydown", { key });
    },
    audio: () => FakeAudioContext.instances[0],
    sockets: () => FakeSocket.instances,
    socket: () => FakeSocket.instances.at(-1),
    // Presses a sample button and lets the speech socket say ready, so the turn is open and fed.
    async sampleTurn(buttonId) {
      await app.click(buttonId);
      const socket = FakeSocket.instances.at(-1);
      if (socket && socket.sentJson().every((message) => message.t !== "turn"))
        socket.serverSend({ t: "ready", model: "vosk-test", max_turn_s: 60 });
      await app.settle();
      return FakeSocket.instances.at(-1);
    },
    stop() {
      console.warn = realWarn;
      for (const name of GLOBALS) {
        if (saved[name]) Object.defineProperty(globalThis, name, saved[name]);
        else delete globalThis[name];
      }
    },
  };
  return app;
}

// A route that answers only when the test opens it; until then the request is in flight.
export function gated(spec) {
  let open = () => {};
  const gate = new Promise((resolve) => {
    open = resolve;
  });
  return { open, route: async () => (await gate, typeof spec === "function" ? spec() : spec) };
}

export { tick };
