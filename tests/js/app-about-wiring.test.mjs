// The About sheet as the real page wires it (lane R7-4c): the real app.js and index.html in the fake DOM.
// The fake has no <dialog>, so each test gives the dialog OBJECT its own showModal, close and getBoundingClientRect;
// the helpers of modules/about-sheet.js and modules/send-probe.js are the real ones. Nothing here is a browser:
// the native Esc, the focus trap, the backdrop and the real securitypolicyviolation event are not exercised.
import assert from "node:assert/strict";
import { test } from "node:test";
import { PROBE_URL } from "../../app/static/modules/send-probe.js";
import { HINDI, RED_SIGN, recordOf, startApp } from "./support/app-harness.mjs";

const BOX = Object.freeze({ left: 200, right: 600, top: 100, bottom: 500 });
const OUTSIDE = Object.freeze({ clientX: 20, clientY: 20 });
const INSIDE = Object.freeze({ clientX: 400, clientY: 300 });
const PROBE_WAIT_MS = 800;
const SAMPLE_LIST_URL = "/api/fixtures"; // the picker's list, asked for when the sheet opens (lane R75b2)
const OPEN_SETTLED_MS = 600; // longer than the 400 ms after which a click on the backdrop may close the sheet
const AUTO_READBACK_MS = 1500;
const VIOLATION = Object.freeze({ effectiveDirective: "connect-src", blockedURI: PROBE_URL, disposition: "enforce" });
const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है";
const READBACK = "लक्ष्मी देवी, बीपी एक सौ पचास बटा सौ। ख़तरे का संकेत";
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const EXTRACT = {
  json: {
    record: recordOf({ danger_signs: [RED_SIGN] }),
    readback_hi: READBACK,
    red: ["ANC_HIGH_BP"],
    missing: ["beneficiary", "visit_type"],
  },
};

// Gives the fake dialog the three things the page's code calls on a real one, and counts the calls.
function stubDialog(app) {
  const dialog = app.byId("about-sheet");
  const calls = { showModal: 0, close: 0 };
  dialog.open = false;
  dialog.showModal = () => {
    calls.showModal += 1;
    dialog.open = true;
  };
  dialog.close = () => {
    calls.close += 1;
    dialog.open = false;
  };
  dialog.getBoundingClientRect = () => ({ ...BOX });
  return { dialog, calls };
}

// The page's fetch, replaced after boot: every call is recorded and the request fails, as a refused one does.
function refusingFetch() {
  const calls = [];
  globalThis.fetch = (url, options) => {
    calls.push({ url, options });
    return Promise.reject(new TypeError("Failed to fetch"));
  };
  return calls;
}

// The page's Date.now (the moment the sheet opened) is driven by hand: `later(ms)` moves it on.
function handClock(startMs = 1_000_000) {
  const real = Date.now;
  let now = startMs;
  Date.now = () => now;
  return {
    later: (ms) => {
      now += ms;
    },
    restore: () => {
      Date.now = real;
    },
  };
}

// Replaces focus() of one element by a recorder (the fake's own focus is not called any more): each call
// keeps its options and whether the element was disabled at that moment, since a disabled button cannot take focus.
function recordFocus(element) {
  const calls = [];
  element.focus = (options) => calls.push({ options, disabled: element.disabled });
  return calls;
}

// The result line as the page builds it: the Hindi sentence in a span, then its English gloss line.
function assertResultLine(app, hindi, english, kind) {
  const line = app.byId("about-result");
  assert.equal(line.children.length, 2);
  const [hindiNode, englishNode] = line.children;
  assert.equal(hindiNode.localName, "span");
  assert.equal(hindiNode.textContent, hindi);
  assert.equal(englishNode.localName, "small");
  assert.equal(englishNode.getAttribute("class"), "gloss");
  assert.equal(englishNode.getAttribute("lang"), "en");
  assert.equal(englishNode.textContent, english);
  assert.equal(line.getAttribute("data-kind"), kind);
}

test("the trigger opens the sheet once, empties the old result line and puts the focus on the heading", async () => {
  const app = await startApp();
  try {
    const { calls } = stubDialog(app);
    const line = app.byId("about-result");
    line.textContent = "an older answer";
    line.setAttribute("data-kind", "blocked");
    await app.click("about-open");
    assert.equal(calls.showModal, 1);
    assert.equal(app.text("about-result"), "");
    assert.equal(line.getAttribute("data-kind"), null);
    assert.equal(app.focusedId(), "about-title");
    await app.click("about-open");
    assert.equal(calls.showModal, 1, "a sheet that is already open is not opened a second time");
  } finally {
    app.stop();
  }
});

test("the close button closes the sheet and the focus goes back to the trigger", async () => {
  const app = await startApp();
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    await app.click("about-close");
    assert.equal(calls.close, 1);
    assert.equal(dialog.open, false);
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
  }
});

test("a click on the dimmed area outside the box closes the sheet, a click inside the box does not", async () => {
  const app = await startApp();
  const hand = handClock();
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    hand.later(OPEN_SETTLED_MS); // the first moments after the open ignore a backdrop click (lane R74d2)
    dialog.fire("click", INSIDE);
    dialog.fire("click", {});
    assert.equal(calls.close, 0, "a point inside the box, or none, leaves the sheet open");
    dialog.fire("click", OUTSIDE);
    assert.equal(calls.close, 1);
    assert.equal(dialog.open, false);
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
    hand.restore();
  }
});

test("the close event of the dialog, which Esc raises too, puts the focus back on the trigger", async () => {
  const app = await startApp();
  try {
    const { dialog } = stubDialog(app);
    await app.click("about-open");
    assert.equal(app.focusedId(), "about-title");
    dialog.open = false;
    dialog.fire("close");
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
  }
});

test("opening the sheet asks only for the same-origin sample list; the one request out is sent by the probe button, to the probe address, with no body", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    const calls = refusingFetch();
    await app.click("about-open");
    await app.settle(PROBE_WAIT_MS);
    assert.deepEqual(
      calls.map((c) => c.url),
      [SAMPLE_LIST_URL],
      "the sheet opens with the one same-origin request for the sample picker and nothing to the probe address",
    );
    await app.click("about-probe");
    const probes = calls.filter((c) => c.url === PROBE_URL);
    assert.equal(probes.length, 1);
    assert.equal(probes[0].options.mode, "no-cors");
    assert.equal(probes[0].options.credentials, "omit");
    assert.equal("body" in probes[0].options, false);
    await app.settle(PROBE_WAIT_MS);
    assert.equal(calls.filter((c) => c.url === PROBE_URL).length, 1, "one press sends one request");
    assert.equal(calls.length, 2, "the sample list and the one probe request are all that was sent");
  } finally {
    app.stop();
  }
});

test("the probe shows the blocked line with the directive when the browser reports the refusal", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    await app.click("about-probe");
    assert.equal(app.byId("about-probe").disabled, true, "the button waits while the probe runs");
    assert.equal(app.text("about-result"), "");
    app.doc.fire("securitypolicyviolation", VIOLATION);
    await app.settle();
    assertResultLine(app, `${HINDI["about.blocked"]} (connect-src)`, HINDI["about.blocked_gloss"], "blocked");
    assert.equal(app.byId("about-probe").disabled, false);
  } finally {
    app.stop();
  }
});

test("with no report from the browser the line says not blocked, and a rejected request alone is not a refusal", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    await app.click("about-probe");
    await app.settle(PROBE_WAIT_MS - 100);
    assert.equal(app.byId("about-probe").disabled, true, "still waiting before the wait is over");
    assert.equal(app.text("about-result"), "");
    await app.settle(100);
    assertResultLine(app, HINDI["about.not_blocked"], HINDI["about.not_blocked_gloss"], "open");
    assert.equal(app.byId("about-probe").disabled, false);
  } finally {
    app.stop();
  }
});

test("a violation of some other policy or address does not count as the probe's refusal", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    await app.click("about-probe");
    app.doc.fire("securitypolicyviolation", { ...VIOLATION, effectiveDirective: "img-src" });
    app.doc.fire("securitypolicyviolation", { ...VIOLATION, blockedURI: "https://example.com/" });
    await app.settle(PROBE_WAIT_MS);
    assertResultLine(app, HINDI["about.not_blocked"], HINDI["about.not_blocked_gloss"], "open");
  } finally {
    app.stop();
  }
});

test("the same verdict twice is written again: the line is empty while the second probe runs", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    await app.click("about-probe");
    await app.settle(PROBE_WAIT_MS);
    assertResultLine(app, HINDI["about.not_blocked"], HINDI["about.not_blocked_gloss"], "open");
    await app.click("about-probe");
    assert.equal(app.text("about-result"), "", "the old verdict is gone at once");
    assert.equal(app.byId("about-result").children.length, 0, "and so are its two lines");
    assert.equal(app.byId("about-result").getAttribute("data-kind"), null);
    await app.settle(PROBE_WAIT_MS);
    assertResultLine(app, HINDI["about.not_blocked"], HINDI["about.not_blocked_gloss"], "open");
  } finally {
    app.stop();
  }
});

test("opening the sheet again empties the verdict of the last visit", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    await app.click("about-probe");
    await app.settle(PROBE_WAIT_MS);
    assertResultLine(app, HINDI["about.not_blocked"], HINDI["about.not_blocked_gloss"], "open");
    await app.click("about-close");
    await app.click("about-open");
    assert.equal(app.text("about-result"), "");
    assert.equal(app.byId("about-result").children.length, 0);
    assert.equal(app.byId("about-result").getAttribute("data-kind"), null);
  } finally {
    app.stop();
  }
});

async function readbackWithSheet(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
  await app.settle(AUTO_READBACK_MS);
  const [source] = app.audio().sources;
  assert.equal(app.state(), "readback");
  assert.equal(source.started, 1);
  return source;
}

test("Esc with the sheet open closes the sheet and does not stop the read-back that is playing", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    stubDialog(app);
    const source = await readbackWithSheet(app);
    await app.click("about-open");
    app.press("Escape");
    await app.settle();
    assert.equal(source.stopped, 0, "the clip keeps playing");
    assert.equal(app.state(), "readback");
  } finally {
    app.stop();
  }
});

test("Esc with the sheet closed still stops the read-back, and it does so again once the sheet was closed", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    stubDialog(app);
    const source = await readbackWithSheet(app);
    await app.click("about-open");
    await app.click("about-close");
    app.press("Escape");
    await app.settle();
    assert.ok(source.stopped >= 1, "Esc stops the read-back when no sheet is open");
    assert.equal(app.state(), "awaiting-confirm");
  } finally {
    app.stop();
  }
});

test("Esc with the sheet never opened stops the read-back, as before the sheet existed", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    const source = await readbackWithSheet(app);
    app.press("Escape");
    await app.settle();
    assert.ok(source.stopped >= 1);
    assert.equal(app.state(), "awaiting-confirm");
  } finally {
    app.stop();
  }
});

// ---- lane R74d2: the double click, the drag and the focus of the probe button ----

test("a double click on the trigger keeps the sheet open: its second click lands on the backdrop at once", async () => {
  const app = await startApp();
  const hand = handClock();
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    dialog.fire("pointerdown", OUTSIDE);
    hand.later(120);
    dialog.fire("click", { ...OUTSIDE, detail: 2 });
    assert.equal(calls.close, 0, "the second click of a double click, 120 ms after the open");
    dialog.fire("pointerdown", OUTSIDE);
    dialog.fire("click", { ...OUTSIDE, detail: 1 });
    assert.equal(calls.close, 0, "a backdrop click inside the first 400 ms is ignored too");
    hand.later(OPEN_SETTLED_MS);
    dialog.fire("pointerdown", OUTSIDE);
    dialog.fire("click", { ...OUTSIDE, detail: 2 });
    assert.equal(calls.close, 0, "a double click never closes the sheet, whenever it comes");
    dialog.fire("pointerdown", OUTSIDE);
    dialog.fire("click", { ...OUTSIDE, detail: 1 });
    assert.equal(calls.close, 1, "a lone click on the backdrop after the first moments closes it");
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
    hand.restore();
  }
});

test("a press that starts inside the box and a click that ends on the backdrop leaves the sheet open", async () => {
  const app = await startApp();
  const hand = handClock();
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    hand.later(OPEN_SETTLED_MS);
    dialog.fire("pointerdown", INSIDE);
    dialog.fire("click", OUTSIDE);
    assert.equal(calls.close, 0, "a text selection dragged out of the sheet is not a backdrop click");
    assert.equal(dialog.open, true);
    dialog.fire("pointerdown", OUTSIDE);
    dialog.fire("click", OUTSIDE);
    assert.equal(calls.close, 1, "a press and a click on the backdrop close it");
  } finally {
    app.stop();
    hand.restore();
  }
});

test("after the verdict the focus goes back to the probe button, enabled again, without scrolling", async () => {
  for (const outcome of ["blocked", "open"]) {
    const app = await startApp();
    const hand = handClock();
    try {
      stubDialog(app);
      refusingFetch();
      await app.click("about-open");
      const probe = app.byId("about-probe");
      const focusCalls = recordFocus(probe);
      await app.click("about-probe");
      focusCalls.length = 0; // the click itself put the focus on the button
      assert.equal(probe.disabled, true, "the button waits while the probe runs");
      assert.deepEqual(focusCalls, [], `no focus move while the probe runs (${outcome})`);
      if (outcome === "blocked") app.doc.fire("securitypolicyviolation", VIOLATION);
      await app.settle(PROBE_WAIT_MS);
      assert.equal(probe.disabled, false);
      assert.deepEqual(focusCalls, [{ options: { preventScroll: true }, disabled: false }], outcome);
    } finally {
      app.stop();
      hand.restore();
    }
  }
});

test("when the sheet was closed while the probe ran, the focus is not pulled back to the probe button", async () => {
  const app = await startApp();
  const hand = handClock();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    const focusCalls = recordFocus(app.byId("about-probe"));
    await app.click("about-probe");
    focusCalls.length = 0; // the click itself put the focus on the button
    await app.click("about-close");
    assert.equal(app.focusedId(), "about-open");
    await app.settle(PROBE_WAIT_MS);
    assert.deepEqual(focusCalls, [], "a closed sheet keeps the focus on its trigger");
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
    hand.restore();
  }
});

// ---- lane R75c1: a draft closes the sheet, so the red banner is never under the dimmed backdrop ----

const PLAIN_EXTRACT = {
  json: { record: recordOf(), readback_hi: READBACK, red: [], missing: ["beneficiary", "visit_type"] },
};

// A sample turn is in flight when the sheet opens; the report it heard then becomes a draft behind the open sheet.
async function openSheetDuringTurn(app) {
  const socket = await app.sampleTurn("sample-button");
  const stub = stubDialog(app);
  await app.click("about-open");
  assert.equal(stub.dialog.open, true, "the sheet is open while the turn runs");
  return { socket, ...stub };
}

test("a draft with a red danger sign that arrives while the sheet is open closes the sheet and leaves the banner visible", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    const { socket, calls, dialog } = await openSheetDuringTurn(app);
    socket.serverSend({ t: "turn_end", text: REPORT, reason: "silence" });
    await app.settle();
    assert.equal(dialog.open, false, "no modal sheet stays over the banner");
    assert.equal(calls.close, 1);
    assert.equal(app.visible("danger-banner"), true, "the red banner is on the page");
  } finally {
    app.stop();
  }
});

test("a draft without a danger sign closes the sheet too", async () => {
  const app = await startApp({ routes: { "POST /api/extract": PLAIN_EXTRACT, "POST /api/tts": CLIP } });
  try {
    const { socket, calls, dialog } = await openSheetDuringTurn(app);
    socket.serverSend({ t: "turn_end", text: REPORT, reason: "silence" });
    await app.settle();
    assert.equal(dialog.open, false);
    assert.equal(calls.close, 1);
    assert.equal(app.visible("danger-banner"), false, "no danger sign, no banner");
  } finally {
    app.stop();
  }
});

test("a typed draft that arrives while the sheet is open closes it as well", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.settle();
    assert.equal(dialog.open, false);
    assert.equal(calls.close, 1);
    assert.equal(app.visible("danger-banner"), true);
  } finally {
    app.stop();
  }
});

test("a draft that arrives while the sheet is closed calls close() on nothing", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    const { calls } = stubDialog(app);
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.settle();
    assert.equal(calls.close, 0, "the sheet was never open");
    await app.click("about-open");
    await app.click("about-close");
    const closed = calls.close;
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.settle();
    assert.equal(calls.close, closed, "a sheet that is already closed is left alone");
  } finally {
    app.stop();
  }
});

const swallowEvent = (detail) => ({
  detail,
  stopped: false,
  prevented: false,
  stopPropagation() {
    this.stopped = true;
  },
  preventDefault() {
    this.prevented = true;
  },
});
const clickListeners = (app) => (app.doc.listeners.get("click") || []).length;

test("the close button swallows the second click of a double tap; opening the sheet installs nothing", async () => {
  const app = await startApp();
  try {
    stubDialog(app);
    const atBoot = clickListeners(app);
    await app.click("about-open");
    assert.equal(clickListeners(app), atBoot, "the boot and the opening of the sheet add no click listener");
    await app.click("about-close");
    assert.equal(clickListeners(app), atBoot + 1, "the close button adds the one swallower");
    const second = app.doc.fire("click", swallowEvent(2));
    assert.deepEqual([second.stopped, second.prevented], [true, true]);
  } finally {
    app.stop();
  }
});

test("after the verdict the result line is scrolled into view (block nearest), once, after it was written", async () => {
  for (const outcome of ["blocked", "open"]) {
    const app = await startApp();
    const hand = handClock();
    try {
      stubDialog(app);
      refusingFetch();
      await app.click("about-open");
      const line = app.byId("about-result");
      const calls = [];
      line.scrollIntoView = (options) => calls.push({ options, children: line.children.length });
      await app.click("about-probe");
      assert.deepEqual(calls, [], `not while the probe runs (${outcome})`);
      if (outcome === "blocked") app.doc.fire("securitypolicyviolation", VIOLATION);
      await app.settle(PROBE_WAIT_MS);
      assert.deepEqual(calls, [{ options: { block: "nearest" }, children: 2 }], outcome);
    } finally {
      app.stop();
      hand.restore();
    }
  }
});

test("an element without scrollIntoView (the fake DOM) still gets its line, and nothing throws", async () => {
  const app = await startApp();
  const hand = handClock();
  try {
    stubDialog(app);
    refusingFetch();
    await app.click("about-open");
    const line = app.byId("about-result");
    line.scrollIntoView = undefined;
    await app.click("about-probe");
    await app.settle(PROBE_WAIT_MS);
    assert.equal(line.children.length, 2);
    assert.equal(line.getAttribute("data-kind"), "open");
  } finally {
    app.stop();
    hand.restore();
  }
});

// ---- lane R75d: the focus after a draft closes the sheet, and the backdrop double click ----

// The real <dialog> as the page meets it: close() returns at once, after the browser has put the focus back on the
// element that opened the sheet, and the `close` event is a task of its own that runs later.
function browserLikeClose(app) {
  const { dialog, calls } = stubDialog(app);
  const closeNow = dialog.close;
  dialog.close = () => {
    closeNow();
    app.byId("about-open").focus();
    queueMicrotask(() => dialog.fire("close"));
  };
  return { dialog, calls };
}

test("a draft that arrives behind the open sheet leaves the focus on the record heading, not on the trigger", async () => {
  const app = await startApp({ routes: { "POST /api/extract": EXTRACT, "POST /api/tts": CLIP } });
  try {
    const { calls, dialog } = browserLikeClose(app);
    await app.click("about-open");
    app.type("typed-input", REPORT);
    await app.click("typed-submit");
    await app.settle();
    await app.settle();
    assert.equal(calls.close, 1);
    assert.equal(dialog.open, false);
    assert.equal(app.focusedId(), "record-heading", "the queued close event must not take the focus off the new record");
  } finally {
    app.stop();
  }
});

test("the close button still ends with the focus on the trigger when the close event arrives later", async () => {
  const app = await startApp();
  try {
    browserLikeClose(app);
    await app.click("about-open");
    await app.click("about-close");
    await app.settle();
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
  }
});

test("Esc (the browser closes the dialog by itself) still ends with the focus on the trigger", async () => {
  const app = await startApp();
  try {
    const { dialog } = browserLikeClose(app);
    await app.click("about-open");
    dialog.close();
    await app.settle();
    assert.equal(app.focusedId(), "about-open");
  } finally {
    app.stop();
  }
});

test("a close event with the focus on the body or on the closed sheet still hands it to the trigger", async () => {
  const app = await startApp();
  try {
    const { dialog } = stubDialog(app);
    await app.click("about-open");
    dialog.open = false;
    app.byId("about-title").blur();
    dialog.fire("close");
    assert.equal(app.focusedId(), "about-open", "the focus was on the body");
    await app.click("about-open");
    assert.equal(app.focusedId(), "about-title");
    dialog.open = false;
    dialog.fire("close");
    assert.equal(app.focusedId(), "about-open", "the focus was still inside the closed sheet");
  } finally {
    app.stop();
  }
});

test("a close event that arrives while the focus is on another control does not move it", async () => {
  const app = await startApp();
  try {
    const { dialog } = stubDialog(app);
    await app.click("about-open");
    dialog.open = false;
    app.byId("theme-toggle").focus();
    assert.equal(app.focusedId(), "theme-toggle");
    dialog.fire("close");
    assert.equal(app.focusedId(), "theme-toggle");
  } finally {
    app.stop();
  }
});

test("a backdrop close swallows the second click of a double click; a click that closes nothing arms nothing", async () => {
  const app = await startApp();
  const hand = handClock();
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    const atOpen = clickListeners(app);
    dialog.fire("click", { ...OUTSIDE, detail: 1 }); // the tail of the opening gesture: ignored, so not armed
    assert.equal(calls.close, 0);
    assert.equal(clickListeners(app), atOpen, "an ignored backdrop click arms nothing");
    hand.later(OPEN_SETTLED_MS);
    dialog.fire("click", { ...INSIDE, detail: 1 });
    assert.equal(clickListeners(app), atOpen, "a click inside the box arms nothing");
    dialog.fire("click", { ...OUTSIDE, detail: 1 });
    assert.equal(calls.close, 1);
    assert.equal(clickListeners(app), atOpen + 1, "the backdrop close arms the one swallower");
    const second = app.doc.fire("click", swallowEvent(2));
    assert.deepEqual([second.stopped, second.prevented], [true, true], "the second click never reaches the page");
  } finally {
    app.stop();
    hand.restore();
  }
});
