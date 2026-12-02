// The line beside Save says WHAT is open when one item is open and it is the BP: the label of the BP row, then
// the words of that row ("not recorded", or the doubtful wording). Every word is a string the page already has.
// With any other single item, or with several, it says how many, as it always did. A tap still brings the first
// open item into view and puts the focus on its button.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { createT } from "../../app/static/modules/i18n.js";
import { openItemsText } from "../../app/static/modules/open-items.js";
import { markRowsAmber, renderRecord } from "../../app/static/modules/ui.js";
import { rowsFromRecord } from "../../app/static/modules/view-model.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const DICT = JSON.parse(read("../../app/static/i18n/hi.json"));
const INDEX = read("../../app/static/index.html");
const t = createT(DICT);

const fld = (value = null, extra = {}) => ({ value, source_quote: null, uncertain: false, origin: "speech", ...extra });
const record = (overrides = {}) => ({
  visit_type: fld("antenatal", { origin: "button" }),
  beneficiary: fld({ id: "B03", name: "लक्ष्मी देवी", score: 1 }, { origin: "button" }),
  visit_date: fld("2026-11-28", { origin: "default" }),
  bp: fld({ sys: 120, dia: 80 }),
  weight_kg: fld(),
  temperature: fld(),
  hb_g_dl: fld(),
  ifa_given: fld(),
  referral_to: fld(),
  follow_up_date: fld(),
  symptoms: [],
  danger_signs: [],
  ...overrides,
});

let doc;
beforeEach(() => {
  doc = new FakeDocument(INDEX);
  globalThis.document = doc;
});
afterEach(() => {
  delete globalThis.document;
});

const draw = (rec) => {
  const rows = rowsFromRecord(rec, { t, todayIso: "2026-11-28", draftSource: "voice" });
  renderRecord({ rows, readbackText: "", t });
};
const line = () => doc.getElementById("open-items");
const words = () => line().querySelector("span").textContent;

const BP_MISSING = `${DICT["field.bp"]} ${DICT["field.none_said"]}`;
const BP_DOUBTFUL = `${DICT["field.bp"]} ${DICT["field.unsure_value"]}`;

test("the words are composed only of strings that exist in hi.json", () => {
  assert.equal(BP_MISSING, "बीपी दर्ज नहीं हुआ");
  assert.ok(DICT["field.bp"] && DICT["field.none_said"] && DICT["field.unsure_value"]);
});

test("one open item that is a missing BP: the label of the BP and the words for not recorded", () => {
  draw(record({ bp: fld(null) }));
  assert.equal(line().hidden, false);
  assert.equal(line().dataset.count, "1");
  assert.equal(words(), BP_MISSING);
});

test("one open item that is a doubtful BP: the label of the BP and the existing doubtful wording", () => {
  draw(record({ bp: fld({ sys: 150, dia: 100 }, { uncertain: true, source_quote: "डेढ़ सौ बटा सौ" }) }));
  assert.equal(line().dataset.count, "1");
  assert.equal(words(), BP_DOUBTFUL);
});

test("one open item that is not the BP keeps the old words", () => {
  draw(record({ visit_date: fld("2026-11-28", { origin: "default", uncertain: true }) }));
  assert.equal(line().dataset.count, "1");
  assert.equal(words(), DICT["review.open_one"]);
});

test("several open items keep the count, the BP among them or not", () => {
  draw(record({ bp: fld(null), visit_date: fld("2026-11-28", { origin: "default", uncertain: true }) }));
  assert.equal(line().dataset.count, "2");
  assert.equal(words(), t("review.open_many", { n: 2 }));
});

test("a BP that is read and not in doubt is not an open item: the line is hidden", () => {
  draw(record());
  assert.equal(line().hidden, true);
});

test("rows refused by the server for being empty are named too: one BP row marked amber reads as the BP", () => {
  draw(record());
  markRowsAmber(["bp"]);
  assert.equal(line().hidden, false);
  assert.equal(words(), DICT["field.bp"] + " " + DICT["field.unsure_value"], "it has a value, so the doubtful words");
});

test("a tap brings the first open item into view and gives its button the focus", () => {
  draw(record({ bp: fld(null) }));
  const row = doc.getElementById("record-bp");
  const asked = [];
  row.scrollIntoView = (options) => asked.push(options);
  line().fire("click");
  assert.deepEqual(asked, [{ block: "center" }]);
  assert.equal(doc.activeElement.id, "bp-fix-open");
});

test("openItemsText on its own: one BP row, with and without a value; no rows; a row that is not the BP", () => {
  assert.equal(openItemsText([{ key: "bp", value: "" }], t), BP_MISSING);
  assert.equal(openItemsText([{ key: "bp", value: "150/100" }], t), BP_DOUBTFUL);
  assert.equal(openItemsText([{ key: "weight_kg", value: "58" }], t), DICT["review.open_one"]);
  assert.equal(openItemsText([], t), t("review.open_many", { n: 0 }));
  assert.equal(
    openItemsText([{ key: "bp", value: "" }, { key: "weight_kg", value: "" }], t),
    t("review.open_many", { n: 2 }),
  );
});
