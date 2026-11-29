// Client for the /ws/stt protocol (C1). One socket, one turn at a time, no reconnect and no replay:
// when the socket drops the page says so and the user taps the mic again.
import { ENDPOINTS } from "./api.js";
import { cleanAlternatives } from "./nbest.js";

const HELLO_TIMEOUT_MS = 5000;
const MAX_TURN_WORDS = 200;
const SOCKET_OPEN = 1;
const SAMPLE_RATE = 16000;

export function wsUrl(loc) {
  const scheme = loc.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${loc.host}${ENDPOINTS.ws}`;
}

export class SttError extends Error {
  constructor(code, message) {
    super(message || code);
    this.name = "SttError";
    this.code = code;
  }
}

export class SttSession {
  constructor({
    url,
    WebSocketImpl = globalThis.WebSocket,
    setTimeoutImpl = setTimeout,
    clearTimeoutImpl = clearTimeout,
    onEvent = () => {},
  }) {
    this._url = url;
    this._WebSocketImpl = WebSocketImpl;
    this._setTimeout = setTimeoutImpl;
    this._clearTimeout = clearTimeoutImpl;
    this._onEvent = onEvent;
    this._conn = null;
    this._sending = false; // between startTurn() and endTurn(): the client may send frames
    this._awaitingEnd = false; // between startTurn() and the server's turn_end
    this._words = [];
  }

  get isOpen() {
    const conn = this._conn;
    return Boolean(
      conn && conn.ready && conn.socket.readyState === SOCKET_OPEN,
    );
  }

  connect() {
    const conn = this._conn;
    if (conn && conn.ready && conn.socket.readyState === SOCKET_OPEN)
      return Promise.resolve(conn.info);
    if (conn && !conn.ready) return conn.promise;
    return this._open();
  }

  startTurn(mode) {
    if (!this.isOpen)
      throw new SttError("not_open", "speech session is not open");
    this._words = [];
    this._sending = true;
    this._awaitingEnd = true;
    this._send(JSON.stringify({ t: "turn", mode }));
  }

  // Returns true while the page may keep feeding audio. After the server ended the turn on its own
  // (silence, max length) frames are dropped here, because the server would ignore them anyway.
  sendFrame(pcm) {
    if (!this._sending || !this.isOpen) return false;
    if (this._awaitingEnd) this._conn.socket.send(pcm);
    return true;
  }

  endTurn() {
    if (!this._sending) return;
    this._sending = false;
    if (this._awaitingEnd && this.isOpen)
      this._send(JSON.stringify({ t: "end_turn" }));
  }

  close() {
    const conn = this._conn;
    if (!conn) return;
    this._conn = null;
    this._resetTurn();
    if (!conn.ready) {
      conn.fail("closed", "closed by the page");
      return;
    }
    conn.socket.close(1000);
    this._emit({
      t: "closed",
      expected: true,
      midTurn: false,
      reason: "client",
      code: 1000,
    });
  }

  _send(text) {
    this._conn.socket.send(text);
  }

  _emit(event) {
    this._onEvent(event);
  }

  _resetTurn() {
    this._sending = false;
    this._awaitingEnd = false;
  }

  _open() {
    const socket = new this._WebSocketImpl(this._url);
    const conn = {
      socket,
      ready: false,
      failed: false,
      info: null,
      lastError: null,
    };
    this._conn = conn;
    this._resetTurn();
    this._words = [];

    conn.promise = new Promise((resolve, reject) => {
      const timer = this._setTimeout(
        () => conn.fail("timeout", "no ready from the speech engine"),
        HELLO_TIMEOUT_MS,
      );
      conn.succeed = (info) => {
        this._clearTimeout(timer);
        conn.ready = true;
        conn.info = info;
        resolve(info);
      };
      conn.fail = (code, message) => {
        if (conn.ready || conn.failed) return;
        conn.failed = true;
        this._clearTimeout(timer);
        if (this._conn === conn) this._conn = null;
        socket.close();
        reject(new SttError(code, message));
      };
    });

    socket.addEventListener("open", () => {
      socket.send(JSON.stringify({ t: "hello", v: 1, rate: SAMPLE_RATE }));
    });
    socket.addEventListener("message", (event) => this._onMessage(conn, event));
    socket.addEventListener("close", (event) => this._onClose(conn, event));
    return conn.promise;
  }

  _onMessage(conn, event) {
    if (this._conn !== conn || typeof event.data !== "string") return;
    let msg;
    try {
      msg = JSON.parse(event.data);
    } catch (error) {
      this._emit({
        t: "error",
        code: "bad_frame",
        msg: `unreadable server message: ${error.message}`,
        fatal: false,
      });
      return;
    }
    switch (msg.t) {
      case "ready":
        if (!conn.ready)
          conn.succeed({ model: msg.model, max_turn_s: msg.max_turn_s });
        break;
      case "error":
        if (!conn.ready) {
          conn.fail(msg.code, msg.msg);
          break;
        }
        conn.lastError = msg.code;
        // a fatal error ends the turn: the close that follows is then no second loss of it
        if (msg.fatal) this._resetTurn();
        this._emit({
          t: "error",
          code: msg.code,
          msg: msg.msg,
          fatal: Boolean(msg.fatal),
        });
        break;
      case "partial":
        this._emit({ t: "partial", text: msg.text, audio_ms: msg.audio_ms });
        break;
      case "final": {
        const words = Array.isArray(msg.words) ? msg.words : [];
        this._words = [...this._words, ...words].slice(0, MAX_TURN_WORDS);
        this._emit({ t: "final", text: msg.text, words });
        break;
      }
      case "turn_end": {
        // The alternatives belong to the turn that is waiting for its end; a turn_end that no turn
        // waits for (a stale or repeated one) carries none, so they cannot reach another turn.
        const alts = this._awaitingEnd ? cleanAlternatives(msg.alts) : [];
        this._awaitingEnd = false;
        this._emit({
          t: "turn_end",
          text: msg.text,
          reason: msg.reason,
          words: this._words,
          alts,
        });
        break;
      }
      default:
        break;
    }
  }

  _onClose(conn, event) {
    if (this._conn !== conn) return;
    if (!conn.ready) {
      conn.fail("closed", `socket closed before ready (${event.code})`);
      return;
    }
    const midTurn = this._awaitingEnd;
    this._conn = null;
    this._resetTurn();
    this._emit({
      t: "closed",
      expected: false,
      midTurn,
      reason: conn.lastError || "closed",
      code: event.code,
    });
  }
}
