// Tracks the live turn that is being opened (permission prompt, worklet, socket) so that a second
// press of the microphone button can cancel it before it begins, instead of ending a turn that has
// not started and leaving it to open behind a button that says idle.
export class TurnGate {
  constructor() {
    this._token = 0;
    this._starting = false;
  }

  get starting() {
    return this._starting;
  }

  // A new turn begins to open; every older one becomes stale.
  begin() {
    this._token += 1;
    this._starting = true;
    return this._token;
  }

  isCurrent(token) {
    return token === this._token;
  }

  // The turn finished opening. False when it was abandoned or replaced meanwhile: do not go on.
  opened(token) {
    if (token !== this._token) return false;
    this._starting = false;
    return true;
  }

  // Drops whatever is starting; its token no longer opens anything.
  abandon() {
    this._token += 1;
    this._starting = false;
  }

  // The turn is over or never began; nothing is starting any more.
  finish() {
    this._starting = false;
  }

  // What a press of the microphone button means: "start" a turn, "abandon" one that is still
  // opening, or "end" one that is open.
  pressAction(listening) {
    if (!listening) return "start";
    return this._starting ? "abandon" : "end";
  }
}
