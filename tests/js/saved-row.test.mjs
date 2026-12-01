// The saved-visit rows. Two visits for the same woman used to read as the same line, which looks like a
// duplicate. Each row now carries what tells them apart: the time it was saved, the BP when there is one,
// the word for a correction with its count, and the first danger quote. Every word is an existing one.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { renderSaved } from "../../app/static/modules/ui.js";
import { savedRowModel } from "../../app/static/modules/view-model.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);
const TODAY = "2026-11-30";

const flag = (quote, level = "red") => ({ code: "ANC_HIGH_BP", level, source_quote: quote, sources: ["rule"] });
const visit = (overrides = {}) => ({
  id: "v_1",
  beneficiary_id: "B03",
  beneficiary_name: "लक्ष्मी देवी",
  visit_date: "2026-11-30",
  created_at: "2026-11-30T16:12:04+05:30",
  record: { bp: { value: { sys: 150, dia: 100 }, source_quote: "एक सौ पचास बटा सौ" } },
  danger: [flag("तेज़ सिरदर्द"), flag("धुंधला दिखना")],
  confirmed_via: "voice",
  corrections: 1,
  ...overrides,
});

test("the model takes the time from created_at as it is, with no time zone arithmetic", () => {
  assert.equal(savedRowModel(visit(), TODAY).time, "16:12");
  assert.equal(savedRowModel(visit({ created_at: "2026-11-30T00:05:59+05:30" }), TODAY).time, "00:05");
});

test("the model gives the BP as sys/dia, and nothing when there is none", () => {
  assert.equal(savedRowModel(visit(), TODAY).bp, "150/100");
  assert.equal(savedRowModel(visit({ record: { bp: { value: null } } }), TODAY).bp, null);
  assert.equal(savedRowModel(visit({ record: {} }), TODAY).bp, null);
  assert.equal(savedRowModel(visit({ record: undefined }), TODAY).bp, null);
});

test("the model counts the corrections and names the first danger quote", () => {
  const model = savedRowModel(visit(), TODAY);
  assert.equal(model.corrections, 1);
  assert.equal(model.hasDanger, true);
  assert.equal(model.dangerQuote, "तेज़ सिरदर्द");
  const plain = savedRowModel(visit({ danger: [], corrections: 0 }), TODAY);
  assert.equal(plain.corrections, 0);
  assert.equal(plain.hasDanger, false);
  assert.equal(plain.dangerQuote, null);
});

test("a bad or missing created_at leaves the time out instead of showing a wrong one", () => {
  assert.equal(savedRowModel(visit({ created_at: undefined }), TODAY).time, null);
  assert.equal(savedRowModel(visit({ created_at: "yesterday" }), TODAY).time, null);
});

test("the model keeps the name and the date text the row always had", () => {
  const model = savedRowModel(visit(), TODAY);
  assert.equal(model.name, "लक्ष्मी देवी");
  assert.equal(model.dateText, "आज (सोम 30 नव)");
});

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const items = () => doc.querySelectorAll("li").filter((li) => li.attributes.get("data-testid") === "saved-item");
const rowText = (li) => li.querySelectorAll("span").map((span) => span.textContent);

test("two visits for one woman render as two different rows, newest first", () => {
  const older = visit({ id: "v_1", created_at: "2026-11-30T16:10:09+05:30", corrections: 0, record: { bp: { value: { sys: 110, dia: 70 } } }, danger: [] });
  const newer = visit({ id: "v_2", created_at: "2026-11-30T16:12:04+05:30" });
  renderSaved({ visits: [newer, older], todayIso: TODAY, t });
  const [first, second] = items();
  assert.notEqual(first.textContent, second.textContent, "the two rows read the same");
  assert.deepEqual(rowText(first).slice(0, 2), ["लक्ष्मी देवी", "आज (सोम 30 नव)"]);
  assert.ok(first.textContent.includes("16:12"));
  assert.ok(first.textContent.includes("150/100"));
  assert.ok(first.textContent.includes(`${DICT["src.correction"]}: 1`), "the correction word and its count");
  assert.ok(first.textContent.includes(DICT["chip.danger"]), "the danger chip stays");
  assert.ok(first.textContent.includes("तेज़ सिरदर्द"), "the first danger quote");
  assert.ok(!first.textContent.includes("धुंधला दिखना"), "only the first quote");
  assert.ok(second.textContent.includes("16:10"));
  assert.ok(second.textContent.includes("110/70"));
  assert.ok(!second.textContent.includes(DICT["src.correction"]), "no correction, no word");
  assert.ok(!second.textContent.includes(DICT["chip.danger"]), "no danger, no chip");
});

test("the BP carries its existing label, and the rows keep their test hooks and order", () => {
  renderSaved({ visits: [visit({ id: "v_2", confirmed_via: "button" }), visit({ id: "v_1" })], todayIso: TODAY, t });
  const rows = items();
  assert.equal(rows.length, 2);
  assert.ok(rows[0].textContent.includes(`${DICT["field.bp"]} 150/100`));
  assert.deepEqual(rows.map((li) => li.dataset.confirmedVia), ["button", "voice"]);
});

test("a visit with no BP, no corrections and no danger shows a short row, with the BP marked as not recorded", () => {
  renderSaved({ visits: [visit({ record: {}, corrections: 0, danger: [] })], todayIso: TODAY, t });
  const [row] = items();
  const notRecorded = `${DICT["field.bp"]} ${DICT["field.none_said"]}`;
  assert.deepEqual(rowText(row), ["लक्ष्मी देवी", "आज (सोम 30 नव)", "16:12", notRecorded]);
  const marked = row.querySelectorAll("span").filter((span) => span.dataset.missing === "bp");
  assert.deepEqual(marked.map((span) => span.textContent), [notRecorded], "only the BP part is marked");
  assert.equal(row.querySelectorAll(".chip").length, 0, "no danger chip");
  assert.ok(!row.textContent.includes(DICT["src.correction"]), "no correction word");
});

test("a BP that was recorded is shown as it is and is not marked as missing", () => {
  renderSaved({ visits: [visit({ corrections: 0, danger: [] })], todayIso: TODAY, t });
  const [row] = items();
  assert.deepEqual(rowText(row), ["लक्ष्मी देवी", "आज (सोम 30 नव)", "16:12", `${DICT["field.bp"]} 150/100`]);
  assert.equal(row.querySelectorAll("span").filter((span) => span.dataset.missing !== undefined).length, 0);
});

test("the empty note shows only while there are no rows", () => {
  renderSaved({ visits: [], todayIso: TODAY, t });
  assert.equal(doc.getElementById("saved-empty").hidden, false);
  assert.equal(items().length, 0);
  renderSaved({ visits: [visit()], todayIso: TODAY, t });
  assert.equal(doc.getElementById("saved-empty").hidden, true);
});

test("a name or a quote is text, never markup", () => {
  renderSaved({ visits: [visit({ beneficiary_name: "<img src=x>", danger: [flag("<b>खून</b>")] })], todayIso: TODAY, t });
  const [row] = items();
  assert.ok(row.textContent.includes("<img src=x>"));
  assert.ok(row.textContent.includes("<b>खून</b>"));
  assert.equal(row.querySelectorAll("img").length, 0);
  assert.equal(row.querySelectorAll("b").length, 0);
});
