// Drives the real page: the mute choice is written to the tab's sessionStorage when the switch is pressed and
// read back when the page starts, so a reload keeps the voice as she left it. Muted from storage means the
// read-back does not speak; a page with no stored choice starts with the voice on.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const KEY = "bd-muted";
const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: "बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत",
    red: ["ANC_HIGH_BP"],
    missing: ["visit_type"],
  },
};
const ROUTES = { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP };

function fakeStorage(initial = {}) {
  const items = new Map(Object.entries(initial));
  return {
    items,
    getItem: (key) => (items.has(key) ? items.get(key) : null),
    setItem: (key, value) => items.set(key, String(value)),
    removeItem: (key) => items.delete(key),
  };
}

// The window the page runs in is the fake one that the harness installed.
const pageWindow = () => globalThis.window;
const pressed = (app) => app.byId("mute-toggle").getAttribute("aria-pressed");

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
  await app.settle(AUTO_READBACK_MS);
}

test("pressing mute writes the choice to the tab's session storage, and pressing again takes it away", async () => {
  const app = await startApp();
  try {
    const storage = fakeStorage();
    pageWindow().sessionStorage = storage;
    await app.click("mute-toggle");
    assert.equal(pressed(app), "true");
    assert.equal(storage.items.get(KEY), "1");
    await app.click("mute-toggle");
    assert.equal(pressed(app), "false");
    assert.equal(storage.items.has(KEY), false);
  } finally {
    app.stop();
  }
});

test("the choice is never written to localStorage, which outlives the tab", async () => {
  const app = await startApp();
  try {
    const touched = [];
    const watch = (name) => (...args) => touched.push([name, ...args]);
    pageWindow().localStorage = { getItem: watch("get"), setItem: watch("set"), removeItem: watch("remove") };
    pageWindow().sessionStorage = fakeStorage();
    await app.click("mute-toggle");
    await app.click("mute-toggle");
    assert.deepEqual(touched, []);
  } finally {
    app.stop();
  }
});

test("a page whose storage is missing or blocked still mutes and unmutes", async () => {
  const app = await startApp();
  try {
    await app.click("mute-toggle");
    assert.equal(pressed(app), "true");
    const blocked = () => {
      throw new DOMException("storage is blocked", "SecurityError");
    };
    pageWindow().sessionStorage = { getItem: blocked, setItem: blocked, removeItem: blocked };
    await app.click("mute-toggle");
    assert.equal(pressed(app), "false");
    await app.click("mute-toggle");
    assert.equal(pressed(app), "true");
  } finally {
    app.stop();
  }
});

test("a page that starts with the choice stored comes up muted, with the switch saying so", async () => {
  const app = await startApp({ storage: fakeStorage({ [KEY]: "1" }) });
  try {
    assert.equal(pressed(app), "true");
    assert.equal(app.byId("mute-toggle").querySelector("span").textContent, HINDI["mute.unmute"]);
  } finally {
    app.stop();
  }
});

test("a muted page does not speak the read-back, and a page with no stored choice does", async () => {
  const quiet = await startApp({ routes: ROUTES, secure: true, storage: fakeStorage({ [KEY]: "1" }) });
  try {
    await typedReport(quiet);
    assert.equal(quiet.state(), "awaiting-confirm", "the read-back was skipped");
    assert.equal(quiet.audio()?.sources.length ?? 0, 0, "something was played");
  } finally {
    quiet.stop();
  }
  const loud = await startApp({ routes: ROUTES, secure: true, storage: fakeStorage() });
  try {
    await typedReport(loud);
    assert.equal(loud.state(), "readback", "the read-back is being spoken");
    assert.equal(loud.audio().sources.length, 1);
  } finally {
    loud.stop();
  }
});

test("a stored value that is not the mute leaves the voice on", async () => {
  for (const value of ["0", "true", ""]) {
    const app = await startApp({ storage: fakeStorage({ [KEY]: value }) });
    try {
      assert.equal(pressed(app), "false", `"${value}" muted the page`);
    } finally {
      app.stop();
    }
  }
});

test("pressing mute, then starting the page again on the same storage, keeps it muted", async () => {
  const storage = fakeStorage();
  const first = await startApp({ storage });
  try {
    await first.click("mute-toggle");
  } finally {
    first.stop();
  }
  const second = await startApp({ storage });
  try {
    assert.equal(pressed(second), "true");
    await second.click("mute-toggle");
  } finally {
    second.stop();
  }
  const third = await startApp({ storage });
  try {
    assert.equal(pressed(third), "false");
  } finally {
    third.stop();
  }
});
