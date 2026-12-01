// Drives the real page: the BP row has a button that opens one panel with two number boxes; what is typed
// there goes to the server as the same text the typed box would send, and the card changes where she is.
import { FakeElement } from "./support/fake-dom.mjs";
import { pressKey, typeInto } from "./support/fake-dom-inputs.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { HINDI, gated, recordOf, startApp } from "./support/app-harness.mjs";

const t = createT(HINDI);
const REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है";
const READBACK = "लक्ष्मी देवी, बीपी नहीं मिला";
const HALF_TYPED = "आधा लिखा हुआ बदलाव";
const AUTO_READBACK_MS = 1500;
const CLIP = { json: { key: "k1", url: "/tts/k1.wav", cached: false, engine: "piper" } };
const SAVED = { status: 201, json: { id: 1, red: [] } };
const BP_TEXT = /^BP (\d+)\/(\d+)$/;

const fld = (value, extra = {}) => ({ value, source_quote: null, uncertain: false, origin: "speech", ...extra });
const noBp = (extra = {}) => recordOf({ visit_type: fld("antenatal", { origin: "button" }), bp: fld(null), ...extra });
const extractOf = (record) => ({ json: { record, readback_hi: READBACK, red: [], missing: [] } });

// The server's answer to a typed "BP 150/100": the new reading, labelled a correction, and nothing else.
const patchBp = (call) => {
  const [, sys, dia] = BP_TEXT.exec(call.body.text);
  return {
    json: {
      command: { kind: "patch", ask: null, field: "bp" },
      record: {
        ...call.body.record,
        bp: fld({ sys: Number(sys), dia: Number(dia) }, { source_quote: `${sys} / ${dia}`, origin: "correction" }),
      },
      speak_text: "",
      changed: ["bp"],
      red: [],
      missing: [],
    },
  };
};
const refuse = (call) => ({
  json: {
    command: { kind: "ask", ask: "need_value", field: null },
    record: call.body.record,
    speak_text: "",
    changed: [],
    red: [],
    missing: [],
  },
});
const routes = (extra = {}) => ({
  "POST /api/extract": extractOf(noBp()),
  "POST /api/tts": CLIP,
  "POST /api/visits": SAVED,
  "POST /api/reply": patchBp,
  ...extra,
});

const replyCalls = (app) => app.net.calls.filter((call) => call.url === "/api/reply");
const visitCalls = (app) => app.net.calls.filter((call) => call.method === "POST" && call.url === "/api/visits");

async function typedReport(app) {
  app.type("typed-input", REPORT);
  await app.click("typed-submit");
}

async function openPanel(app) {
  await app.click("bp-fix-open");
}

function fill(app, sys, dia) {
  typeInto(app.byId("numfix-sys"), sys);
  typeInto(app.byId("numfix-dia"), dia);
}

async function fix(app, sys, dia) {
  await openPanel(app);
  fill(app, sys, dia);
  await app.click("numfix-send");
}

async function withApp(run, extra = {}) {
  const app = await startApp({ routes: routes(extra) });
  try {
    await typedReport(app);
    await run(app);
  } finally {
    app.stop();
  }
}

// ---- the button in the BP row ----

test("the BP row has one fix button, last in the row, with no test id of a row", async () => {
  await withApp((app) => {
    const row = app.byId("record-bp");
    const button = row.children.at(-1);
    assert.equal(button.localName, "button");
    assert.equal(button.id, "bp-fix-open");
    assert.equal(button.getAttribute("data-testid"), "bp-fix-open");
    assert.ok(!button.getAttribute("data-testid").startsWith("record-"));
    assert.equal(button.getAttribute("type"), "button");
    assert.equal(row.children.filter((child) => child.localName === "button").length, 1);
    assert.equal(app.doc.querySelectorAll("#record-rows button").length, 1, "no other row has a button");
    assert.equal(button.querySelector("span").textContent, HINDI["numfix.open"]);
    const gloss = button.querySelector(".gloss");
    assert.equal(gloss.textContent, HINDI["numfix.open_gloss"]);
    assert.equal(gloss.getAttribute("lang"), "en");
  });
});

test("the button is the same whether the BP is missing, doubtful or read", async () => {
  const states = [
    noBp(),
    noBp({ bp: fld({ sys: 150, dia: 100 }, { uncertain: true, source_quote: "एक सौ पचास बटा सौ" }) }),
    noBp({ bp: fld({ sys: 120, dia: 80 }, { source_quote: "एक सौ बीस बटा अस्सी" }) }),
  ];
  const seen = [];
  for (const record of states) {
    const app = await startApp({ routes: routes({ "POST /api/extract": extractOf(record) }) });
    try {
      await typedReport(app);
      const button = app.byId("record-bp").children.at(-1);
      seen.push([button.id, button.textContent, button.getAttribute("aria-controls")]);
    } finally {
      app.stop();
    }
  }
  assert.equal(new Set(seen.map((entry) => entry.join("|"))).size, 1, "the label of the button changes with the row");
  assert.equal(seen[0][2], "numeric-fix");
});

test("a visit that is not antenatal has no BP row, so no button and no panel to open", async () => {
  const newborn = recordOf({ visit_type: fld("newborn", { origin: "button" }), bp: fld(null) });
  const app = await startApp({ routes: routes({ "POST /api/extract": extractOf(newborn) }) });
  try {
    await typedReport(app);
    assert.equal(app.byId("record-bp"), null);
    assert.equal(app.byId("bp-fix-open"), null);
    assert.equal(app.visible("numeric-fix"), false);
  } finally {
    app.stop();
  }
});

// ---- the panel ----

test("the panel is one container in the workbench, beside the card and outside the rows, and starts hidden", async () => {
  await withApp((app) => {
    const panel = app.byId("numeric-fix");
    assert.equal(panel.parentNode.id, "workbench");
    assert.equal(app.byId("record-card").contains(panel), false);
    assert.equal(app.byId("record-rows").contains(panel), false);
    assert.equal(panel.hidden, true);
    assert.equal(panel.children.length, 0);
  });
});

test("opening it shows two number boxes with the bounds, a preview and two buttons, each with a gloss", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    assert.equal(app.visible("numeric-fix"), true);
    const sys = app.byId("numfix-sys");
    const dia = app.byId("numfix-dia");
    for (const [input, min, max] of [
      [sys, "60", "260"],
      [dia, "30", "160"],
    ]) {
      assert.equal(input.localName, "input");
      assert.equal(input.type, "number");
      assert.equal(input.inputMode, "numeric");
      assert.deepEqual([input.min, input.max, input.step], [min, max, "1"]);
      assert.equal(input.getAttribute("data-testid"), input.id);
    }
    assert.equal(app.focusedId(), "numfix-sys");
    for (const [id, key] of [
      ["numfix-sys", "numfix.sys"],
      ["numfix-dia", "numfix.dia"],
    ]) {
      const label = app.doc.querySelector(`label[for="${id}"]`);
      assert.equal(label.querySelector("span").textContent, HINDI[key]);
      assert.equal(label.querySelector(".gloss").textContent, HINDI[`${key}_gloss`]);
    }
    assert.equal(app.text("numfix-preview"), "BP –/–");
    const send = app.byId("numfix-send");
    const close = app.byId("numfix-close");
    assert.equal(send.querySelector("span").textContent, HINDI["typed.submit_change"]);
    assert.equal(send.querySelector(".gloss").textContent, HINDI["typed.submit_change_gloss"]);
    assert.equal(close.querySelector("span").textContent, HINDI["numfix.close"]);
    assert.equal(close.querySelector(".gloss").textContent, HINDI["numfix.close_gloss"]);
    assert.notEqual(close.querySelector("span").textContent, HINDI["draft.cancel"], "close is not cancel");
    assert.equal(app.byId("numfix-message").hidden, true);
  });
});

test("the preview follows the boxes and is the exact text that will be sent", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    typeInto(app.byId("numfix-sys"), "150");
    assert.equal(app.text("numfix-preview"), "BP 150/–");
    typeInto(app.byId("numfix-dia"), "100");
    const preview = app.text("numfix-preview");
    assert.equal(preview, "BP 150/100");
    await app.click("numfix-send");
    assert.equal(replyCalls(app)[0].body.text, preview);
  });
});

test("opening it scrolls the panel into view where the browser can", async () => {
  const seen = [];
  FakeElement.prototype.scrollIntoView = function scrollIntoView(options) {
    seen.push([this.id, options]);
  };
  try {
    await withApp(async (app) => {
      await openPanel(app);
      assert.deepEqual(seen.filter(([id]) => id === "numeric-fix"), [["numeric-fix", { block: "nearest" }]]);
    });
  } finally {
    delete FakeElement.prototype.scrollIntoView;
  }
});

test("opening it stops a read-back that is being spoken and leaves the page waiting for a decision", async () => {
  await withApp(async (app) => {
    await app.settle(AUTO_READBACK_MS);
    assert.equal(app.state(), "readback");
    const [source] = app.audio().sources;
    assert.equal(source.stopped, 0);
    await openPanel(app);
    assert.ok(source.stopped >= 1, "the read-back is still playing");
    assert.equal(app.state(), "awaiting-confirm");
    assert.equal(app.visible("stop-button"), false);
    assert.equal(app.visible("numeric-fix"), true);
  });
});

test("opening it twice does not rebuild the panel or lose what was typed", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    typeInto(app.byId("numfix-sys"), "150");
    const panel = app.byId("numeric-fix");
    const before = panel.children[0];
    await openPanel(app);
    assert.equal(panel.children[0], before);
    assert.equal(app.byId("numfix-sys").value, "150");
    assert.equal(app.focusedId(), "numfix-sys");
  });
});

// ---- sending ----

test("sending sends the typed-box text through the reply route, with the body a typed correction has", async () => {
  await withApp(async (app) => {
    await fix(app, "150", "100");
    const calls = replyCalls(app);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/reply");
    assert.equal(calls[0].body.text, "BP 150/100");
    assert.deepEqual(Object.keys(calls[0].body).sort(), ["record", "state", "text"]);
    assert.deepEqual(calls[0].body.record.bp, noBp().bp, "the draft is sent as it stands");
    assert.equal(calls[0].body.state, "review", "the state the page is in is sent, as a typed change sends it");
    assert.equal(app.net.calls.filter((call) => call.url === "/api/extract").length, 1, "no new draft is made");
  });
});

test("the panel and the typed box send the same request for the same text", async () => {
  const bodies = [];
  for (const how of ["typed", "panel"]) {
    const app = await startApp({ routes: routes() });
    try {
      await typedReport(app);
      if (how === "typed") {
        app.type("typed-input", "BP 150/100");
        await app.click("typed-submit");
      } else {
        await fix(app, "150", "100");
      }
      bodies.push(replyCalls(app)[0].body);
    } finally {
      app.stop();
    }
  }
  assert.deepEqual(bodies[1], bodies[0]);
});

test("a sent fix changes the BP row to a certain value from a correction, and no other row", async () => {
  await withApp(async (app) => {
    const rowsNow = () => app.byId("record-rows").children;
    const ids = () => rowsNow().map((row) => row.id);
    const snapshot = () => Object.fromEntries(rowsNow().map((row) => [row.id, row.textContent + row.dataset.value + row.dataset.source]));
    const before = snapshot();
    await fix(app, "150", "100");
    const after = snapshot();
    const row = app.byId("record-bp");
    assert.equal(row.dataset.value, "150/100");
    assert.equal(row.dataset.source, "correction");
    assert.equal(row.dataset.status, "ok");
    assert.equal(row.querySelector(".unsure"), null);
    assert.deepEqual(ids(), Object.keys(before));
    const changed = Object.keys(after).filter((id) => after[id] !== before[id]);
    assert.deepEqual(changed, ["record-bp"]);
  });
});

test("after the reply the panel is closed, the row flashes and is scrolled to, and the focus is on its button", async () => {
  const scrolled = [];
  FakeElement.prototype.scrollIntoView = function scrollIntoView(options) {
    scrolled.push([this.id, options]);
  };
  try {
    await withApp(async (app) => {
      await fix(app, "150", "100");
      assert.equal(app.visible("numeric-fix"), false);
      assert.equal(app.byId("numeric-fix").children.length, 0);
      assert.equal(app.byId("record-bp").classList.contains("flash"), true);
      assert.deepEqual(scrolled.filter(([id]) => id === "record-bp"), [["record-bp", { block: "nearest" }]]);
      assert.equal(app.focusedId(), "bp-fix-open");
      assert.equal(app.byId("bp-fix-open").parentNode, app.byId("record-bp"), "the focus is on the new button");
      await app.settle(2000);
      assert.equal(app.byId("record-bp").classList.contains("flash"), false);
    });
  } finally {
    delete FakeElement.prototype.scrollIntoView;
  }
});

test("a half-typed change in the typed box is not cleared by a fix", async () => {
  await withApp(async (app) => {
    app.type("typed-input", HALF_TYPED);
    await fix(app, "150", "100");
    assert.equal(app.byId("typed-input").value, HALF_TYPED);
  });
});

test("each fix counts as one correction, and the count sent on save stops at three", async () => {
  await withApp(async (app) => {
    await fix(app, "150", "100");
    await app.click("confirm-button");
    assert.equal(visitCalls(app)[0].body.corrections, 1);
  });
  await withApp(async (app) => {
    for (const [sys, dia] of [["150", "100"], ["140", "90"], ["130", "85"], ["120", "80"]]) await fix(app, sys, dia);
    assert.equal(replyCalls(app).length, 4, "the panel still works after the third fix");
    assert.equal(app.byId("record-bp").dataset.value, "120/80");
    await app.click("confirm-button");
    assert.equal(visitCalls(app)[0].body.corrections, 3);
  });
});

test("the boxes are empty again the next time the panel is opened", async () => {
  await withApp(async (app) => {
    await fix(app, "150", "100");
    await openPanel(app);
    assert.equal(app.byId("numfix-sys").value, "");
    assert.equal(app.byId("numfix-dia").value, "");
    assert.equal(app.text("numfix-preview"), "BP –/–");
  });
});

test("Enter in a box sends, and the key press is taken so nothing else acts on it", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "150", "100");
    const event = pressKey(app.byId("numfix-dia"), "Enter");
    await app.settle();
    assert.equal(event.defaultPrevented, true);
    assert.equal(replyCalls(app)[0].body.text, "BP 150/100");
    assert.equal(app.byId("record-bp").dataset.value, "150/100");
  });
});

test("Enter on a button is left to the button: the fix is sent once", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "150", "100");
    const event = pressKey(app.byId("numfix-send"), "Enter");
    await app.settle();
    assert.equal(event.defaultPrevented, false);
    assert.equal(replyCalls(app).length, 0, "only the click of the button sends");
  });
});

// ---- numbers that do not fit are refused before anything is sent ----

test("a number outside its range is refused with a message about that number, and nothing is sent", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "261", "100");
    await app.click("numfix-send");
    assert.equal(replyCalls(app).length, 0);
    const message = app.byId("numfix-message");
    assert.equal(message.hidden, false);
    assert.equal(message.textContent, t("numfix.sys_range", { min: 60, max: 260 }));
    assert.equal(app.byId("numfix-sys").getAttribute("aria-invalid"), "true");
    assert.equal(app.byId("numfix-dia").getAttribute("aria-invalid"), null);
    assert.equal(app.focusedId(), "numfix-sys");
    assert.equal(app.visible("numeric-fix"), true);
    fill(app, "200", "161");
    await app.click("numfix-send");
    assert.equal(app.byId("numfix-message").textContent, t("numfix.dia_range", { min: 30, max: 160 }));
    assert.equal(app.byId("numfix-dia").getAttribute("aria-invalid"), "true");
    assert.equal(app.byId("numfix-sys").getAttribute("aria-invalid"), null, "the mark moves to the box at fault");
    assert.equal(app.focusedId(), "numfix-dia");
    assert.equal(replyCalls(app).length, 0);
  });
});

test("an upper number that is not above the lower one is refused", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "100", "100");
    await app.click("numfix-send");
    assert.equal(replyCalls(app).length, 0);
    assert.equal(app.text("numfix-message"), HINDI["numfix.order"]);
  });
});

test("an empty box is refused and gets the focus", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    typeInto(app.byId("numfix-sys"), "150");
    await app.click("numfix-send");
    assert.equal(replyCalls(app).length, 0);
    assert.equal(app.text("numfix-message"), HINDI["numfix.need_both"]);
    assert.equal(app.focusedId(), "numfix-dia");
  });
});

test("the message and the mark go away as soon as a box is typed in again", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "261", "100");
    await app.click("numfix-send");
    assert.equal(app.byId("numfix-message").hidden, false);
    typeInto(app.byId("numfix-sys"), "160");
    assert.equal(app.byId("numfix-message").hidden, true);
    assert.equal(app.byId("numfix-sys").getAttribute("aria-invalid"), null);
  });
});

// ---- when the server does not take it ----

test("a refusal from the server is said in the panel in words about the BP, and no correction is counted", async () => {
  await withApp(
    async (app) => {
      await fix(app, "150", "100");
      assert.equal(replyCalls(app).length, 1);
      assert.equal(app.visible("numeric-fix"), true, "the panel stays so the numbers can be mended");
      assert.equal(app.byId("numfix-sys").value, "150");
      assert.equal(app.text("numfix-message"), HINDI["numfix.refused"]);
      assert.notEqual(app.text("toast"), HINDI["field.required"], "the generic answer to a refusal is the wrong words");
      assert.equal(app.byId("record-bp").dataset.value, "");
      assert.equal(app.state(), "awaiting-confirm");
      await app.click("confirm-button");
      assert.equal(visitCalls(app)[0].body.corrections, 0);
    },
    { "POST /api/reply": refuse },
  );
});

test("a reply that never arrives keeps the panel and its numbers, and says the record could not be changed", async () => {
  await withApp(
    async (app) => {
      await fix(app, "150", "100");
      assert.equal(app.visible("numeric-fix"), true);
      assert.equal(app.byId("numfix-sys").value, "150");
      assert.equal(app.byId("numfix-dia").value, "100");
      assert.equal(app.text("toast"), HINDI["draft.fail"]);
      assert.equal(app.byId("numfix-send").disabled, false, "she can try again");
    },
    { "POST /api/reply": { status: 500, json: { error: { code: "boom" } } } },
  );
});

test("pressing Send twice while the reply is out sends once, and the button is off meanwhile", async () => {
  const slow = gated(null);
  await withApp(
    async (app) => {
      await openPanel(app);
      fill(app, "150", "100");
      app.byId("numfix-send").click();
      app.byId("numfix-send").click();
      await app.settle();
      assert.equal(app.byId("numfix-send").disabled, true);
      pressKey(app.byId("numfix-dia"), "Enter");
      await app.settle();
      slow.open();
      await app.settle();
      assert.equal(replyCalls(app).length, 1);
      assert.equal(app.byId("record-bp").dataset.value, "150/100");
    },
    {
      "POST /api/reply": async (call) => {
        await slow.route();
        return patchBp(call);
      },
    },
  );
});

// ---- closing it ----

test("the close button shuts the panel without sending and puts the focus back on the row's button", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "150", "100");
    await app.click("numfix-close");
    assert.equal(app.visible("numeric-fix"), false);
    assert.equal(replyCalls(app).length, 0);
    assert.equal(app.focusedId(), "bp-fix-open");
    assert.equal(app.byId("record-bp").dataset.value, "");
  });
});

test("Escape in a box closes the panel and puts the focus back on the row's button", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "150", "100");
    const event = pressKey(app.byId("numfix-dia"), "Escape");
    await app.settle();
    assert.equal(event.defaultPrevented, true);
    assert.equal(app.visible("numeric-fix"), false);
    assert.equal(replyCalls(app).length, 0);
    assert.equal(app.focusedId(), "bp-fix-open");
  });
});

test("a change made elsewhere draws the rows again but leaves the open panel and its numbers alone", async () => {
  await withApp(
    async (app) => {
      await openPanel(app);
      typeInto(app.byId("numfix-sys"), "150");
      app.type("typed-input", "नहीं, फ़ॉलो-अप परसों");
      await app.click("typed-submit");
      assert.equal(app.byId("record-follow_up_date").dataset.value, "2026-12-01");
      assert.equal(app.visible("numeric-fix"), true);
      assert.equal(app.byId("numfix-sys").value, "150");
      assert.equal(app.byId("record-bp").children.at(-1).id, "bp-fix-open", "the new row has its button");
      assert.equal(app.byId("record-rows").contains(app.byId("numeric-fix")), false);
    },
    {
      "POST /api/reply": (call) => ({
        json: {
          command: { kind: "patch", ask: null, field: "follow_up_date" },
          record: {
            ...call.body.record,
            follow_up_date: fld("2026-12-01", { source_quote: "परसों", origin: "correction" }),
          },
          speak_text: "",
          changed: ["follow_up_date"],
          red: [],
          missing: [],
        },
      }),
    },
  );
});

test("cancelling the draft closes the panel and empties it, and a new record starts without it", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "150", "100");
    app.byId("numfix-sys").focus();
    await app.click("cancel-draft");
    assert.equal(app.visible("numeric-fix"), false);
    assert.equal(app.byId("numeric-fix").children.length, 0);
    assert.notEqual(app.focusedId(), "body", "the focus does not fall to the page");
  });
});

test("saving the visit closes the panel too", async () => {
  await withApp(async (app) => {
    await openPanel(app);
    fill(app, "150", "100");
    await app.click("confirm-button");
    assert.equal(app.state(), "saved");
    assert.equal(app.visible("numeric-fix"), false);
    assert.equal(app.byId("numeric-fix").children.length, 0);
  });
});
