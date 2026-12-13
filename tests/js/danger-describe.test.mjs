// A screen reader moves to the record heading when the card appears. If the danger banner is up it is read
// as the heading's description, once: the description is taken off when the focus leaves the heading, so
// the fallback focus after Stop does not read the danger a second time. The banner itself stays an alert.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { describeUntilBlur } from "../../app/static/modules/danger-describe.js";
import { FakeDocument } from "./support/fake-dom.mjs";

const INDEX = readFileSync(new URL("../../app/static/index.html", import.meta.url), "utf8");
const DESCRIPTION = "danger-title danger-chips danger-action";
const DESCRIBED_BY = "aria-describedby";

function page({ bannerHidden }) {
  const doc = new FakeDocument(INDEX);
  const banner = doc.getElementById("danger-banner");
  banner.hidden = bannerHidden;
  return { doc, banner, heading: doc.getElementById("record-heading") };
}

test("the three parts of the banner that are read have ids in the page, and the English line and the caveat do not", () => {
  const { doc } = page({ bannerHidden: false });
  for (const id of DESCRIPTION.split(" ")) assert.ok(doc.getElementById(id), `#${id} is missing from index.html`);
  assert.equal(doc.getElementById("danger-title").localName, "strong");
  assert.equal(doc.getElementById("danger-chips").localName, "ul");
  assert.equal(doc.getElementById("danger-action").localName, "p");
  assert.equal(doc.querySelectorAll("#danger-banner .gloss")[0].id, "", "the English gloss is not part of it");
  assert.equal(doc.querySelector('#danger-banner [data-i18n="danger.note"]').id, "", "the caveat is not part of it");
  assert.equal(doc.getElementById("danger-banner").getAttribute("role"), "alert", "the alert stays");
});

test("a visible banner is the description of the heading, by its title, chips and action in that order", () => {
  const { banner, heading } = page({ bannerHidden: false });
  describeUntilBlur(heading, banner);
  assert.equal(heading.getAttribute(DESCRIBED_BY), DESCRIPTION);
});

test("a hidden banner leaves the heading with no description, and takes away one left from before", () => {
  const { banner, heading } = page({ bannerHidden: true });
  describeUntilBlur(heading, banner);
  assert.equal(heading.getAttribute(DESCRIBED_BY), null);
  heading.setAttribute(DESCRIBED_BY, DESCRIPTION);
  describeUntilBlur(heading, banner);
  assert.equal(heading.getAttribute(DESCRIBED_BY), null);
});

test("the description comes off when the focus leaves the heading, once", () => {
  const { banner, heading } = page({ bannerHidden: false });
  describeUntilBlur(heading, banner);
  heading.fire("blur");
  assert.equal(heading.getAttribute(DESCRIBED_BY), null);
  heading.setAttribute(DESCRIBED_BY, "kept-by-someone-else");
  heading.fire("blur");
  assert.equal(heading.getAttribute(DESCRIBED_BY), "kept-by-someone-else", "the listener is spent after one blur");
});

test("described again for a new record, the heading is described again and goes quiet at its next blur", () => {
  const { banner, heading } = page({ bannerHidden: false });
  describeUntilBlur(heading, banner);
  heading.fire("blur");
  describeUntilBlur(heading, banner);
  assert.equal(heading.getAttribute(DESCRIBED_BY), DESCRIPTION);
  heading.fire("blur");
  assert.equal(heading.getAttribute(DESCRIBED_BY), null);
});

test("a page without a heading or a banner does nothing and does not throw", () => {
  const { banner, heading } = page({ bannerHidden: false });
  assert.doesNotThrow(() => describeUntilBlur(null, banner));
  assert.doesNotThrow(() => describeUntilBlur(heading, null));
  assert.equal(heading.getAttribute(DESCRIBED_BY), null);
});
