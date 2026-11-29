import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { SttSession } from "../../app/static/modules/ws-client.js";
import { FakeClock, FakeSocket, tick } from "./support/fakes.mjs";

const URL = "ws://localhost:3000/ws/stt";
const READY = { t: "ready", model: "vosk-model-small-hi-0.22", max_turn_s: 60 };

beforeEach(() => FakeSocket.reset());

async function connected() {
  const clock = new FakeClock();
  const events = [];
  const session = new SttSession({
    url: URL,
    WebSocketImpl: FakeSocket,
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
    onEvent: (event) => events.push(event),
  });
  const pending = session.connect();
  await tick();
  const socket = FakeSocket.instances.at(-1);
  socket.serverSend(READY);
  await pending;
  return { session, socket, events };
}

const lastTurnEnd = (events) => events.filter((e) => e.t === "turn_end").at(-1);

test("turn_end carries the alternatives the server sent, next to the text", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("report");
  socket.serverSend({
    t: "turn_end",
    text: "बीपी एक सौ पचास बटा सौ",
    reason: "silence",
    alts: ["बीपी एक सौ पचास बटा", "बीपी एक सौ पचास"],
  });
  const end = lastTurnEnd(events);
  assert.equal(end.text, "बीपी एक सौ पचास बटा सौ");
  assert.equal(end.reason, "silence");
  assert.deepEqual(end.alts, ["बीपी एक सौ पचास बटा", "बीपी एक सौ पचास"]);
});

test("a server that sends no alts works as before: the turn_end has an empty list", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("report");
  socket.serverSend({ t: "final", text: "बीपी", words: [{ w: "बीपी", c: 0.9 }] });
  socket.serverSend({ t: "turn_end", text: "बीपी", reason: "silence" });
  const end = lastTurnEnd(events);
  assert.deepEqual(end.alts, []);
  assert.equal(end.text, "बीपी");
  assert.deepEqual(end.words, [{ w: "बीपी", c: 0.9 }]);
  assert.equal(end.reason, "silence");
});

test("malformed alts never throw and never reach the page", async () => {
  const { session, socket, events } = await connected();
  for (const alts of [null, "बीपी", 7, {}, [null, 3, {}], ["", "  "], false]) {
    session.startTurn("confirm");
    socket.serverSend({ t: "turn_end", text: "हाँ", reason: "silence", alts });
    assert.deepEqual(lastTurnEnd(events).alts, [], `for ${JSON.stringify(alts)}`);
  }
  assert.equal(events.filter((e) => e.t === "turn_end").length, 7);
  assert.equal(events.some((e) => e.t === "error"), false);
});

test("alts are trimmed, at most four, and each is cut to 2000 characters", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("report");
  socket.serverSend({
    t: "turn_end",
    text: "x",
    reason: "max_turn",
    alts: [" एक ", "", "दो", "क".repeat(2500), "चार", "पाँच", "छह"],
  });
  const { alts } = lastTurnEnd(events);
  assert.equal(alts.length, 4);
  assert.deepEqual([alts[0], alts[1], alts[3]], ["एक", "दो", "चार"]);
  assert.equal(Array.from(alts[2]).length, 2000);
});

test("the alts of one turn are not carried into the next turn", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("report");
  socket.serverSend({ t: "turn_end", text: "एक", reason: "silence", alts: ["अ"] });
  session.startTurn("correct");
  socket.serverSend({ t: "turn_end", text: "दो", reason: "silence" });
  const ends = events.filter((e) => e.t === "turn_end");
  assert.deepEqual(ends[0].alts, ["अ"]);
  assert.deepEqual(ends[1].alts, []);
});

test("a turn_end that arrives when no turn is waiting for one carries no alts", async () => {
  const { session, socket, events } = await connected();
  socket.serverSend({ t: "turn_end", text: "देर से", reason: "silence", alts: ["देर"] });
  assert.deepEqual(lastTurnEnd(events).alts, []);

  session.startTurn("report");
  socket.serverSend({ t: "turn_end", text: "ठीक", reason: "silence", alts: ["ठीक है"] });
  socket.serverSend({ t: "turn_end", text: "ठीक", reason: "silence", alts: ["दोहराया"] });
  const ends = events.filter((e) => e.t === "turn_end");
  assert.deepEqual(ends[1].alts, ["ठीक है"]);
  assert.deepEqual(ends[2].alts, [], "a second turn_end for the same turn is stale");
});
