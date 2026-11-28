import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { SttSession } from "../../app/static/modules/ws-client.js";
import { FakeClock, FakeSocket, tick } from "./support/fakes.mjs";

const URL = "ws://localhost:3000/ws/stt";
const READY = { t: "ready", model: "vosk-model-small-hi-0.22", max_turn_s: 60 };
const FRAME = new Int16Array(1600).buffer;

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

test("a fatal error in a turn and the close that follows are one lost turn, not two", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("correct");
  socket.serverSend({ t: "error", code: "idle", msg: "no audio", fatal: true });
  socket.serverClose(1000);
  assert.deepEqual(
    events.map((e) => [e.t, e.code, e.midTurn]),
    [
      ["error", "idle", undefined],
      ["closed", 1000, false],
    ],
  );
  assert.equal(events[1].reason, "idle");
  assert.equal(events[1].expected, false);
  assert.equal(session.sendFrame(FRAME), false, "no frame goes to a turn the server has ended");
});

test("a fatal error ends the turn at once, before the close arrives", async () => {
  const { session, socket } = await connected();
  session.startTurn("report");
  socket.serverSend({ t: "error", code: "stt_unavailable", msg: "model failed", fatal: true });
  assert.equal(session.sendFrame(FRAME), false);
  const sentBefore = socket.sent.length;
  session.endTurn();
  assert.equal(socket.sent.length, sentBefore, "end_turn is not sent for a turn that is already over");
});

test("an error that is not fatal leaves the turn open, and a close in it is still a lost turn", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("report");
  socket.serverSend({ t: "error", code: "bad_frame", msg: "odd frame", fatal: false });
  assert.equal(session.sendFrame(FRAME), true);
  socket.serverClose(1006);
  const closed = events.filter((e) => e.t === "closed");
  assert.equal(closed.length, 1);
  assert.equal(closed[0].midTurn, true);
});
