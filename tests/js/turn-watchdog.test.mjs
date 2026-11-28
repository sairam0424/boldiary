import assert from "node:assert/strict";
import { test } from "node:test";
import { TURN_END_WAIT_MS, createTurnWatchdog } from "../../app/static/modules/turn-watchdog.js";
import { FakeClock } from "./support/fakes.mjs";

function setup() {
  const clock = new FakeClock();
  const stalls = [];
  const watchdog = createTurnWatchdog({
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
    onStall: () => stalls.push(clock.now),
  });
  return { clock, stalls, watchdog };
}

test("the wait for turn_end is a few seconds, not minutes", () => {
  assert.ok(TURN_END_WAIT_MS >= 3000 && TURN_END_WAIT_MS <= 10000);
});

test("an armed watchdog reports a stall once, when the wait is over", () => {
  const { clock, stalls, watchdog } = setup();
  watchdog.arm();
  assert.equal(watchdog.armed, true);
  clock.advance(TURN_END_WAIT_MS - 1);
  assert.deepEqual(stalls, []);
  clock.advance(1);
  assert.deepEqual(stalls, [TURN_END_WAIT_MS]);
  assert.equal(watchdog.armed, false);
  clock.advance(TURN_END_WAIT_MS * 3);
  assert.equal(stalls.length, 1);
  assert.equal(clock.pending, 0);
});

test("a watchdog that is disarmed in time never reports and leaves no timer", () => {
  const { clock, stalls, watchdog } = setup();
  watchdog.arm();
  clock.advance(TURN_END_WAIT_MS - 1);
  watchdog.disarm();
  assert.equal(watchdog.armed, false);
  clock.advance(TURN_END_WAIT_MS * 3);
  assert.deepEqual(stalls, []);
  assert.equal(clock.pending, 0);
  watchdog.disarm();
});

test("arming again starts the wait over", () => {
  const { clock, stalls, watchdog } = setup();
  watchdog.arm();
  clock.advance(TURN_END_WAIT_MS - 100);
  watchdog.arm();
  clock.advance(TURN_END_WAIT_MS - 100);
  assert.deepEqual(stalls, []);
  clock.advance(100);
  assert.equal(stalls.length, 1);
  assert.equal(clock.pending, 0);
});
