import assert from "node:assert/strict";
import { test } from "node:test";
import { TurnGate } from "../../app/static/modules/turn-gate.js";

test("a press decides by whether a turn is listening and whether it has opened yet", () => {
  const gate = new TurnGate();
  assert.equal(gate.pressAction(false), "start");
  const token = gate.begin();
  assert.equal(gate.starting, true);
  assert.equal(gate.pressAction(true), "abandon");
  assert.equal(gate.opened(token), true);
  assert.equal(gate.starting, false);
  assert.equal(gate.pressAction(true), "end");
  gate.finish();
  assert.equal(gate.pressAction(false), "start");
});

test("a turn that was abandoned while it was starting never opens", () => {
  const gate = new TurnGate();
  const token = gate.begin();
  gate.abandon();
  assert.equal(gate.starting, false);
  assert.equal(gate.isCurrent(token), false);
  assert.equal(gate.opened(token), false);
  assert.equal(gate.starting, false);
});

test("a newer turn invalidates an older one that is still starting", () => {
  const gate = new TurnGate();
  const older = gate.begin();
  const newer = gate.begin();
  assert.equal(gate.opened(older), false);
  assert.equal(gate.starting, true);
  assert.equal(gate.opened(newer), true);
});

test("the double tap: the second press abandons, so the start finds a stale token", async () => {
  const gate = new TurnGate();
  const events = [];
  let release = () => {};
  const permission = new Promise((resolve) => {
    release = resolve;
  });

  async function startTurn() {
    const token = gate.begin();
    events.push("starting");
    await permission;
    if (!gate.opened(token)) {
      events.push("start cancelled");
      return;
    }
    events.push("turn open");
  }

  const listening = () => gate.starting;
  const first = startTurn();
  const action = gate.pressAction(listening());
  assert.equal(action, "abandon");
  gate.abandon();
  release();
  await first;
  assert.deepEqual(events, ["starting", "start cancelled"]);
  assert.equal(gate.pressAction(false), "start");
});
