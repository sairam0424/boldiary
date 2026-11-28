import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { SttSession, wsUrl } from "../../app/static/modules/ws-client.js";
import { FakeClock, FakeSocket, tick } from "./support/fakes.mjs";

const URL = "ws://localhost:3000/ws/stt";
const READY = { t: "ready", model: "vosk-model-small-hi-0.22", max_turn_s: 60 };
const FRAME = new Int16Array(1600).buffer;

beforeEach(() => FakeSocket.reset());

function setup() {
  const clock = new FakeClock();
  const events = [];
  const session = new SttSession({
    url: URL,
    WebSocketImpl: FakeSocket,
    setTimeoutImpl: clock.setTimeout,
    clearTimeoutImpl: clock.clearTimeout,
    onEvent: (event) => events.push(event),
  });
  return { clock, events, session };
}

async function connected() {
  const ctx = setup();
  const pending = ctx.session.connect();
  await tick();
  const socket = FakeSocket.instances.at(-1);
  socket.serverSend(READY);
  await pending;
  return { ...ctx, socket };
}

const rejectsWith = (promise, code) =>
  assert.rejects(promise, (error) => {
    assert.equal(error.code, code);
    return true;
  });

test("wsUrl follows the page scheme and connect says hello before anything else", async () => {
  assert.equal(wsUrl({ protocol: "https:", host: "x:1" }), "wss://x:1/ws/stt");
  assert.equal(wsUrl({ protocol: "http:", host: "localhost:3000" }), "ws://localhost:3000/ws/stt");

  const { session, events } = setup();
  const pending = session.connect();
  await tick();
  const [socket] = FakeSocket.instances;
  assert.equal(socket.url, URL);
  assert.deepEqual(socket.sentJson(), [{ t: "hello", v: 1, rate: 16000 }]);
  assert.equal(session.isOpen, false);
  socket.serverSend(READY);
  assert.deepEqual(await pending, { model: READY.model, max_turn_s: 60 });
  assert.equal(session.isOpen, true);
  assert.deepEqual(events, []);
});

test("connect rejects when ready never comes and when the server says busy first", async () => {
  const slow = setup();
  const timedOut = rejectsWith(slow.session.connect(), "timeout");
  await tick();
  slow.clock.advance(4999);
  assert.equal(slow.clock.pending, 1);
  slow.clock.advance(1);
  await timedOut;
  assert.equal(slow.session.isOpen, false);
  assert.ok(FakeSocket.instances[0].readyState >= 2, "the client closes a socket that never got ready");
  assert.deepEqual(slow.events, []);

  const full = setup();
  const refused = rejectsWith(full.session.connect(), "busy");
  await tick();
  const socket = FakeSocket.instances[1];
  socket.serverSend({ t: "error", code: "busy", msg: "all sessions in use", fatal: true });
  socket.serverClose(1013);
  await refused;
  assert.equal(full.session.isOpen, false);
  assert.deepEqual(full.events, []);
});

test("frames flow only inside a turn, and a turn the server already ended is not fed", async () => {
  const { session, socket } = await connected();
  assert.equal(session.sendFrame(FRAME), false);
  assert.equal(socket.sent.length, 1);

  session.startTurn("report");
  assert.deepEqual(socket.sentJson().at(-1), { t: "turn", mode: "report" });
  assert.equal(session.sendFrame(FRAME), true);
  assert.equal(socket.sent.at(-1), FRAME);
  session.endTurn();
  assert.deepEqual(socket.sentJson().at(-1), { t: "end_turn" });
  const afterEnd = socket.sent.length;
  assert.equal(session.sendFrame(FRAME), false);
  assert.equal(socket.sent.length, afterEnd);

  session.startTurn("confirm");
  socket.serverSend({ t: "turn_end", text: "", reason: "silence" });
  const afterServerEnd = socket.sent.length;
  assert.equal(session.sendFrame(FRAME), true);
  assert.equal(socket.sent.length, afterServerEnd);
  session.endTurn();
  assert.equal(socket.sent.length, afterServerEnd);
  assert.equal(session.sendFrame(FRAME), false);
});

test("partial, final and turn_end arrive in order and turn_end carries the turn's words", async () => {
  const { session, socket, events } = await connected();
  session.startTurn("report");
  socket.serverSend({ t: "partial", text: "बीपी", audio_ms: 800 });
  socket.serverSend({ t: "final", text: "बीपी एक", words: [{ w: "बीपी", c: 0.9 }, { w: "एक", c: 0.8 }] });
  socket.serverSend({ t: "final", text: "सौ", words: [{ w: "सौ", c: 0.7 }] });
  socket.serverSend({ t: "turn_end", text: "बीपी एक सौ", reason: "silence" });
  assert.deepEqual(
    events.map((e) => e.t),
    ["partial", "final", "final", "turn_end"],
  );
  assert.deepEqual(events[0], { t: "partial", text: "बीपी", audio_ms: 800 });
  assert.equal(events[1].text, "बीपी एक");
  assert.deepEqual(events[3].words, [
    { w: "बीपी", c: 0.9 },
    { w: "एक", c: 0.8 },
    { w: "सौ", c: 0.7 },
  ]);
  assert.equal(events[3].reason, "silence");
  assert.equal(events[3].text, "बीपी एक सौ");

  session.startTurn("report");
  const many = Array.from({ length: 250 }, (_, i) => ({ w: `w${i}`, c: 0.5 }));
  socket.serverSend({ t: "final", text: "x", words: many });
  socket.serverSend({ t: "turn_end", text: "x", reason: "max_turn" });
  assert.equal(events.at(-1).words.length, 200);
  assert.deepEqual(events.at(-1).words[0], many[0]);

  session.startTurn("correct");
  socket.serverSend({ t: "turn_end", text: "", reason: "no_speech" });
  assert.deepEqual(events.at(-1).words, []);
});

test("a close during a turn is reported once and never reconnects", async () => {
  const { session, socket, events, clock } = await connected();
  session.startTurn("report");
  socket.serverClose(1006);
  assert.equal(events.length, 1);
  assert.equal(events[0].t, "closed");
  assert.equal(events[0].expected, false);
  assert.equal(events[0].midTurn, true);
  clock.advance(60000);
  await tick();
  assert.equal(FakeSocket.instances.length, 1);
  assert.equal(session.isOpen, false);
  assert.equal(session.sendFrame(FRAME), false);
});

test("an idle close outside a turn names its reason, and connect opens a new socket", async () => {
  const { session, socket, events } = await connected();
  socket.serverSend({ t: "error", code: "idle", msg: "no audio", fatal: true });
  socket.serverClose(1000);
  const closed = events.filter((e) => e.t === "closed");
  assert.equal(closed.length, 1);
  assert.equal(closed[0].expected, false);
  assert.equal(closed[0].midTurn, false);
  assert.equal(closed[0].reason, "idle");

  const again = session.connect();
  await tick();
  assert.equal(FakeSocket.instances.length, 2);
  const second = FakeSocket.instances[1];
  assert.deepEqual(second.sentJson(), [{ t: "hello", v: 1, rate: 16000 }]);
  second.serverSend(READY);
  assert.deepEqual(await again, { model: READY.model, max_turn_s: 60 });
});

test("a fatal server error after ready is forwarded", async () => {
  const { socket, events } = await connected();
  socket.serverSend({ t: "error", code: "stt_unavailable", msg: "model failed to load", fatal: true });
  const [error] = events;
  assert.equal(error.t, "error");
  assert.equal(error.code, "stt_unavailable");
  assert.equal(error.fatal, true);
});

test("close reports an expected close and no error", async () => {
  const { session, socket, events } = await connected();
  session.close();
  await tick();
  assert.deepEqual(
    events.map((e) => e.t),
    ["closed"],
  );
  assert.equal(events[0].expected, true);
  assert.equal(session.isOpen, false);
  assert.ok(socket.readyState >= 2);
  session.close();
  assert.equal(events.length, 1);
});
