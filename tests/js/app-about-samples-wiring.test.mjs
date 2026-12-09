// The sample picker of the About sheet as the real page wires it (lane R75b2): the real app.js and index.html in the
// fake DOM. The fake has no <dialog>, so each test gives the dialog OBJECT its own showModal and close; the picker
// section, the view module (about-samples.js) and the helper (sample-picker.js) are the real ones. Nothing here is a
// browser: the real /api/fixtures timing, the disclosure marker of <details> and the sample pill's look are not.
//
// What is pinned: the list is asked for only when the sheet opens (never at boot) and only once; the section shows
// only when the sample button is enabled, no draft is open and the page is idle; a pick closes the sheet FIRST and
// starts the clip turn with THAT clip; the tile keeps playing demo_visit_laxmi; an id that is no story falls back.
// Lane R75c1 adds: the picker is offered in every state in which the tile is usable and no turn is open (after a
// save, a heard-nothing turn and an error too, not only in idle), never during a visit in progress, and a list that
// arrives for an older opening of the sheet is dropped.
import assert from "node:assert/strict";
import { test } from "node:test";
import { HINDI, READY_STATUS, RED_SIGN, gated, recordOf, silentWav, startApp } from "./support/app-harness.mjs";
import { FakeElement } from "./support/fake-dom.mjs";

// The fake DOM has append() but not appendChild(), which modules/about-samples.js calls on a real element:
// the stub lives here, in the test, because tests/js/support is not edited.
let itemsDrawn = 0; // every <li> that modules/about-samples.js appends: three per drawing of the list
FakeElement.prototype.appendChild = function appendChild(node) {
  if (node.localName === "li") itemsDrawn += 1;
  this.append(node);
  return node;
};

const FIXTURES = "/api/fixtures";
const AUDIO = "/fixtures/audio/";
const STORY_ORDER = ["demo_visit_laxmi", "followup_corrected", "no_fever"];
const TILE_CLIP = "demo_visit_laxmi";
const NOT_A_STORY = "demo_correction_followup";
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

// What /api/fixtures lists (FixtureClip.public()): the real labels of fixtures/audio/manifest.json, in an order
// that is NOT the story order, with a clip that is no story (danger_bp) and one that is no report (a correction).
const LIST = Object.freeze([
  { id: NOT_A_STORY, mode: "correct", label_hi: "नमूना: फॉलो अप की तारीख़ सुधारना", label_en: "Sample: correcting the follow-up date" },
  { id: "no_fever", mode: "report", label_hi: "नमूना: बुखार नहीं है, ऐसी जाँच", label_en: "Sample: a visit that says there is no fever" },
  { id: "danger_bp", mode: "report", label_hi: "नमूना: ऊँचा बीपी और तेज़ सिरदर्द", label_en: "Sample: high blood pressure and a bad headache" },
  { id: "demo_visit_laxmi", mode: "report", label_hi: "नमूना: लक्ष्मी देवी की एएनसी जाँच", label_en: "Sample: an antenatal visit for Laxmi Devi" },
  { id: "followup_corrected", mode: "report", label_hi: "नमूना: सामान्य बीपी और फॉलो अप", label_en: "Sample: normal blood pressure with a follow-up" },
]);

const clipRoutes = () =>
  Object.fromEntries(LIST.map(({ id }) => [`GET ${AUDIO}${id}.wav`, { bytes: silentWav() }]));

// Boots the page with the fixture list and every clip answered, plus any extra routes.
const startPicker = (extra = {}) =>
  startApp({
    routes: {
      [`GET ${FIXTURES}`]: { json: LIST },
      ...clipRoutes(),
      "POST /api/extract": EXTRACT,
      "POST /api/tts": CLIP,
      ...extra,
    },
  });

// Gives the fake dialog the two things the page's code calls on a real one, and counts the calls.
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
  dialog.getBoundingClientRect = () => ({ left: 200, right: 600, top: 100, bottom: 500 });
  return { dialog, calls };
}

const listRequests = (app) => app.net.calls.filter((c) => c.url === FIXTURES);
const clipRequests = (app) => app.net.calls.filter((c) => c.url.startsWith(AUDIO)).map((c) => c.url);
const buttonIds = (app) => app.byId("about-samples").querySelectorAll("button").map((b) => b.id);
const storyButtons = (ids) => ids.map((id) => `about-sample-${id}`);

// Opens the sheet with a typed draft behind it: the page then holds an unsaved draft.
async function typeDraft(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
  await app.settle(1500);
  assert.equal(app.state() === "idle", false, "a typed report leaves the idle state");
}

// Runs the listeners the page put on one element with a chosen first argument (the page's own tile passes an Event).
function callListeners(app, id, type, argument) {
  for (const handler of app.byId(id).listeners.get(type) || []) handler(argument);
}

test("booting the page asks for no sample list: the list is fetched when the sheet opens", async () => {
  const app = await startPicker();
  try {
    assert.deepEqual(listRequests(app), []);
    assert.equal(app.byId("about-samples").hidden, true, "the section is hidden in the markup");
  } finally {
    app.stop();
  }
});

test("opening the sheet shows the picker collapsed, with the three stories in story order", async () => {
  const app = await startPicker();
  try {
    const { calls } = stubDialog(app);
    await app.click("about-open");
    assert.equal(calls.showModal, 1);
    const box = app.byId("about-samples");
    assert.equal(box.hidden, false);
    assert.equal(box.open, false, "the details stay collapsed: the judge opens it");
    assert.deepEqual(buttonIds(app), storyButtons(STORY_ORDER));
    assert.equal(app.visible("about-pick"), true);
  } finally {
    app.stop();
  }
});

test("each story button carries its full label, the sample marker included, and its English line", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    await app.click("about-open");
    const first = app.byId("about-sample-demo_visit_laxmi");
    assert.equal(first.querySelector("span").textContent, "नमूना: लक्ष्मी देवी की एएनसी जाँच");
    assert.equal(first.querySelector("small").textContent, "Sample: an antenatal visit for Laxmi Devi");
    assert.equal(first.getAttribute("data-testid"), "about-sample-demo_visit_laxmi");
  } finally {
    app.stop();
  }
});

test("with the sample button disabled the section stays hidden, and the list is not even asked for", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    app.byId("sample-button").disabled = true;
    await app.click("about-open");
    assert.equal(app.byId("about-samples").hidden, true);
    assert.deepEqual(buttonIds(app), []);
    assert.deepEqual(listRequests(app), []);
  } finally {
    app.stop();
  }
});

test("with the speech engine still loading the section stays hidden", async () => {
  const loading = { ...READY_STATUS, stt: { ...READY_STATUS.stt, state: "loading" } };
  const app = await startPicker({ "GET /api/status": { json: loading } });
  try {
    stubDialog(app);
    assert.equal(app.byId("sample-button").disabled, true, "the page itself disables the sample button");
    await app.click("about-open");
    assert.equal(app.byId("about-samples").hidden, true);
  } finally {
    app.stop();
  }
});

test("with a draft open the section is hidden, also when it was shown a moment before", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    await app.click("about-open");
    assert.equal(app.byId("about-samples").hidden, false, "no draft yet: the picker shows");
    await app.click("about-close");
    await typeDraft(app);
    await app.click("about-open");
    assert.equal(app.byId("about-samples").hidden, true);
  } finally {
    app.stop();
  }
});

test("when the list cannot be loaded the section is hidden, and the next open asks again", async () => {
  let answers = 0;
  const flaky = () => {
    answers += 1;
    if (answers === 1) throw new Error("offline");
    return { json: LIST };
  };
  const app = await startPicker({ [`GET ${FIXTURES}`]: flaky });
  try {
    stubDialog(app);
    await app.click("about-open");
    assert.equal(app.byId("about-samples").hidden, true);
    assert.equal(listRequests(app).length, 1);
    assert.ok(app.warnings.some((w) => w.includes("sample list")), "the failure is logged, not swallowed");
    await app.click("about-close");
    await app.click("about-open");
    assert.equal(listRequests(app).length, 2, "a failed list is not remembered");
    assert.equal(app.byId("about-samples").hidden, false);
    assert.deepEqual(buttonIds(app), storyButtons(STORY_ORDER));
  } finally {
    app.stop();
  }
});

test("a list with none of the three stories leaves the section hidden", async () => {
  const none = LIST.filter((clip) => !STORY_ORDER.includes(clip.id));
  const app = await startPicker({ [`GET ${FIXTURES}`]: { json: none } });
  try {
    stubDialog(app);
    await app.click("about-open");
    assert.equal(app.byId("about-samples").hidden, true);
  } finally {
    app.stop();
  }
});

test("a sheet closed while the list was loading is left alone when the list arrives", async () => {
  const slow = gated({ json: LIST });
  const app = await startPicker({ [`GET ${FIXTURES}`]: slow.route });
  try {
    stubDialog(app);
    await app.click("about-open");
    await app.click("about-close");
    slow.open();
    await app.settle();
    assert.equal(app.byId("about-samples").hidden, true);
    assert.deepEqual(buttonIds(app), []);
  } finally {
    app.stop();
  }
});

test("a second open reuses the list and shows each button once", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    await app.click("about-open");
    await app.click("about-close");
    await app.click("about-open");
    assert.equal(listRequests(app).length, 1, "the list promise is reused, never fetched again");
    assert.deepEqual(buttonIds(app), storyButtons(STORY_ORDER));
    assert.equal(app.byId("about-samples").open, false);
  } finally {
    app.stop();
  }
});

test("a click on a story closes the sheet first, gives the focus back, and plays THAT clip", async () => {
  for (const id of STORY_ORDER) {
    const app = await startPicker();
    try {
      const { calls, dialog } = stubDialog(app);
      await app.click("about-open");
      await app.click(`about-sample-${id}`);
      assert.equal(calls.close, 1, id);
      assert.equal(dialog.open, false);
      assert.equal(app.focusedId(), "about-open", `${id}: the focus is back on the trigger`);
      assert.deepEqual(clipRequests(app), [`${AUDIO}${id}.wav`], `${id}: only that clip is fetched`);
      assert.equal(app.state(), "listening");
    } finally {
      app.stop();
    }
  }
});

test("a picked sample runs through the socket as a sample turn, with the sample pill shown", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    await app.click("about-open");
    assert.equal(app.visible("sample-pill"), false, "no sample runs yet");
    const socket = await app.sampleTurn("about-sample-no_fever");
    assert.ok(socket, "the page opened its speech socket");
    assert.ok(socket.sentJson().some((m) => m.t === "turn"), "the turn is started");
    assert.equal(app.visible("sample-pill"), true);
    assert.equal(app.text("sample-pill"), HINDI["sample.label"]);
  } finally {
    app.stop();
  }
});

test("the sample tile (its listener gets an Event) still plays demo_visit_laxmi", async () => {
  const app = await startPicker();
  try {
    await app.click("sample-button");
    assert.deepEqual(clipRequests(app), [`${AUDIO}${TILE_CLIP}.wav`]);
    assert.equal(app.state(), "listening");
  } finally {
    app.stop();
  }
});

test("the click handler of the tile takes a story id and falls back to the tile clip for anything else", async () => {
  const cases = [
    { argument: "no_fever", clip: "no_fever" },
    { argument: "followup_corrected", clip: "followup_corrected" },
    { argument: NOT_A_STORY, clip: TILE_CLIP },
    { argument: "danger_bp", clip: TILE_CLIP },
    { argument: "../secret", clip: TILE_CLIP },
    { argument: { id: "no_fever" }, clip: TILE_CLIP },
    { argument: 42, clip: TILE_CLIP },
    { argument: undefined, clip: TILE_CLIP },
  ];
  for (const { argument, clip } of cases) {
    const app = await startPicker();
    try {
      callListeners(app, "sample-button", "click", argument);
      await app.settle();
      assert.deepEqual(clipRequests(app), [`${AUDIO}${clip}.wav`], `argument ${JSON.stringify(argument)}`);
    } finally {
      app.stop();
    }
  }
});

test("a pick does nothing when the sample button was disabled after the sheet opened", async () => {
  const app = await startPicker();
  try {
    const { calls } = stubDialog(app);
    await app.click("about-open");
    app.byId("sample-button").disabled = true;
    await app.click("about-sample-no_fever");
    assert.equal(calls.close, 0, "the sheet stays open");
    assert.deepEqual(clipRequests(app), []);
    assert.equal(app.state(), "idle");
  } finally {
    app.stop();
  }
});

test("a draft that appeared after the sheet opened closes it, and a late click on a story does nothing", async () => {
  const app = await startPicker();
  try {
    const { calls, dialog } = stubDialog(app);
    await app.click("about-open");
    await typeDraft(app);
    assert.equal(calls.close, 1, "lane R75c1: the draft closes the sheet, so the red banner is not under the backdrop");
    assert.equal(dialog.open, false);
    const before = app.state();
    await app.click("about-sample-no_fever");
    assert.equal(calls.close, 1, "a late click closes nothing a second time");
    assert.deepEqual(clipRequests(app), []);
    assert.equal(app.state(), before, "the draft is not replaced");
  } finally {
    app.stop();
  }
});

// ---- lane R75c1: the states in which the picker is offered ----

const AUDIO_ENDS_MS = 1500; // the auto read-back starts after this
const SAVEABLE = {
  json: {
    record: recordOf({
      beneficiary: { value: { id: "B03", name: "लक्ष्मी देवी" }, source_quote: null, uncertain: false, origin: "card" },
      visit_type: { value: "antenatal", source_quote: null, uncertain: false, origin: "card" },
    }),
    readback_hi: "लक्ष्मी देवी की एएनसी जाँच",
    red: [],
    missing: [],
  },
};
const SAVED_VISIT = { status: 201, json: { id: "v-new", red: [] } };

// A typed report as the page takes it: the draft is open, the state is review (the read-back has not started).
async function submitTyped(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

// A typed report that is saved at once: the page ends in "saved" and never returns to idle.
async function saveTypedVisit(app) {
  await submitTyped(app);
  await app.click("confirm-button");
  await app.settle();
  assert.equal(app.state(), "saved");
}

// A sample turn that the server ends with nothing heard: the page ends in "no-speech".
async function endWithNoSpeech(app) {
  const socket = await app.sampleTurn("sample-button");
  socket.serverSend({ t: "turn_end", text: "", reason: "no_speech" });
  await app.settle();
  assert.equal(app.state(), "no-speech");
}

const expectPicker = (app) => {
  assert.equal(app.byId("about-samples").hidden, false);
  assert.deepEqual(buttonIds(app), storyButtons(STORY_ORDER));
};

test("after a typed visit was saved the page stays in saved, and the sheet still offers the picker", async () => {
  const app = await startPicker({ "POST /api/extract": SAVEABLE, "POST /api/visits": SAVED_VISIT });
  try {
    const { calls } = stubDialog(app);
    await saveTypedVisit(app);
    await app.click("about-open");
    assert.equal(calls.showModal, 1);
    expectPicker(app);
  } finally {
    app.stop();
  }
});

test("a pick while the page is in saved starts THAT clip", async () => {
  const app = await startPicker({ "POST /api/extract": SAVEABLE, "POST /api/visits": SAVED_VISIT });
  try {
    const { calls } = stubDialog(app);
    await saveTypedVisit(app);
    await app.click("about-open");
    await app.click("about-sample-no_fever");
    assert.equal(calls.close, 1, "the sheet closes first");
    assert.deepEqual(clipRequests(app), [`${AUDIO}no_fever.wav`]);
    assert.equal(app.state(), "listening");
  } finally {
    app.stop();
  }
});

test("after a turn that heard nothing the page stays in no-speech, and the picker is offered", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    await endWithNoSpeech(app);
    await app.click("about-open");
    expectPicker(app);
  } finally {
    app.stop();
  }
});

test("after a failed draft the page stays in error, and the picker is offered", async () => {
  const failing = { status: 500, json: { error: { code: "internal" } } };
  const app = await startPicker({ "POST /api/extract": failing });
  try {
    stubDialog(app);
    await submitTyped(app);
    await app.settle();
    assert.equal(app.state(), "error");
    await app.click("about-open");
    expectPicker(app);
  } finally {
    app.stop();
  }
});

// Each of these is a visit in progress: a turn is open, a report is being turned into a draft, or a draft is open.
const IN_PROGRESS = [
  ["listening", async (app) => void (await app.sampleTurn("sample-button"))],
  ["thinking", async (app) => submitTyped(app), () => ({ "POST /api/extract": gated(EXTRACT).route })],
  ["review", async (app) => submitTyped(app)],
  [
    "readback",
    async (app) => {
      await submitTyped(app);
      await app.settle(AUDIO_ENDS_MS);
    },
  ],
  [
    "awaiting-confirm",
    async (app) => {
      await submitTyped(app);
      await app.settle(AUDIO_ENDS_MS);
      app.audio().sources[0].onended();
      await app.settle();
    },
  ],
  [
    "correcting",
    async (app) => {
      await submitTyped(app);
      await app.settle(AUDIO_ENDS_MS);
      await app.click("correct-button");
    },
  ],
];

for (const [name, drive, routes = () => ({})] of IN_PROGRESS) {
  test(`in ${name} the picker stays hidden, and the sheet asks for no list`, async () => {
    const app = await startPicker(routes());
    try {
      stubDialog(app);
      await drive(app);
      assert.equal(app.state(), name);
      const asked = listRequests(app).length; // a sample turn has fetched the list for its own clip
      await app.click("about-open");
      assert.equal(app.byId("about-samples").hidden, true);
      assert.deepEqual(buttonIds(app), []);
      assert.equal(listRequests(app).length, asked, "opening the sheet asks for no list");
    } finally {
      app.stop();
    }
  });
}

test("a pick in a state where no sample may start does nothing (listening)", async () => {
  const app = await startPicker();
  try {
    const { calls } = stubDialog(app);
    await app.click("about-open");
    await app.sampleTurn("sample-button"); // a turn opens behind the sheet
    const before = clipRequests(app);
    await app.click("about-sample-no_fever");
    assert.equal(calls.close, 0, "the sheet stays open");
    assert.deepEqual(clipRequests(app), before, "no second clip is fetched");
    assert.equal(app.state(), "listening");
  } finally {
    app.stop();
  }
});

// ---- lane R75c1: a list that arrives for an older opening of the sheet ----

test("a sheet closed and opened again while the first list is pending draws the list once, in the second opening", async () => {
  const slow = gated({ json: LIST });
  const app = await startPicker({ [`GET ${FIXTURES}`]: slow.route });
  try {
    stubDialog(app);
    await app.click("about-open");
    await app.click("about-close");
    await app.click("about-open");
    const before = itemsDrawn;
    slow.open();
    await app.settle();
    assert.equal(itemsDrawn - before, STORY_ORDER.length, "one drawing, not two");
    assert.equal(app.byId("about-samples").hidden, false);
    assert.deepEqual(buttonIds(app), storyButtons(STORY_ORDER));
  } finally {
    app.stop();
  }
});

test("a list for an older opening is dropped when a draft appeared in between", async () => {
  const slow = gated({ json: LIST });
  const app = await startPicker({ [`GET ${FIXTURES}`]: slow.route });
  try {
    stubDialog(app);
    await app.click("about-open");
    await app.click("about-close");
    await typeDraft(app);
    await app.click("about-open"); // the second opening: a draft is open, so no picker
    assert.equal(app.byId("about-samples").hidden, true);
    slow.open();
    await app.settle();
    assert.equal(app.byId("about-samples").hidden, true, "the stale list must not show the picker");
    assert.deepEqual(buttonIds(app), []);
  } finally {
    app.stop();
  }
});

test("the predicate is re-run after the list arrives: a turn that opened meanwhile hides the picker", async () => {
  const slow = gated({ json: LIST });
  const app = await startPicker({ [`GET ${FIXTURES}`]: slow.route });
  try {
    stubDialog(app);
    await app.click("about-open");
    await app.sampleTurn("sample-button"); // behind the sheet, while the list is still pending
    slow.open();
    await app.settle();
    assert.equal(app.byId("about-samples").hidden, true);
    assert.deepEqual(buttonIds(app), []);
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

test("a pick swallows the second click of a double tap; opening the sheet installs nothing", async () => {
  const app = await startPicker();
  try {
    stubDialog(app);
    const atBoot = clickListeners(app);
    await app.click("about-open");
    assert.equal(clickListeners(app), atBoot, "the boot and the opening of the sheet add no click listener");
    await app.click("about-sample-no_fever");
    assert.equal(clickListeners(app), atBoot + 1, "the pick adds the one swallower");
    const second = app.doc.fire("click", swallowEvent(2));
    assert.deepEqual([second.stopped, second.prevented], [true, true]);
    const quick = app.doc.fire("click", swallowEvent(1));
    assert.deepEqual([quick.stopped, quick.prevented], [true, true], "a single click inside the window goes too");
  } finally {
    app.stop();
  }
});

// ---- lane R75d: a pick with the close event arriving later, and a denied microphone ----

test("a pick still ends with the focus on the trigger when the close event arrives later", async () => {
  const app = await startPicker();
  try {
    const { dialog } = stubDialog(app);
    const closeNow = dialog.close;
    dialog.close = () => {
      closeNow();
      app.byId("about-open").focus(); // the browser gives the focus back to the element that opened the sheet
      queueMicrotask(() => dialog.fire("close"));
    };
    await app.click("about-open");
    await app.click(`about-sample-${TILE_CLIP}`);
    await app.settle();
    assert.equal(app.focusedId(), "about-open");
    assert.equal(app.state(), "listening");
  } finally {
    app.stop();
  }
});

test("a denied microphone leaves the state mic-blocked, and the picker is still offered there", async () => {
  const app = await startApp({
    secure: true,
    routes: { [`GET ${FIXTURES}`]: { json: LIST }, ...clipRoutes(), "POST /api/extract": EXTRACT, "POST /api/tts": CLIP },
  });
  try {
    globalThis.navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("the user said no", "NotAllowedError"));
    await app.click("mic-button");
    await app.settle();
    assert.equal(app.state(), "mic-blocked", "failTurnStart goes to the state the microphone error maps to");
    assert.equal(app.visible("error-banner"), true);
    stubDialog(app);
    await app.click("about-open");
    assert.equal(app.visible("about-samples"), true, "the tile works there, so the picker is offered");
    assert.deepEqual(buttonIds(app), storyButtons(STORY_ORDER));
  } finally {
    app.stop();
  }
});
