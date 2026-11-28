// After the end of a speech turn the page waits for the server's turn_end. A server that never answers
// (a stuck engine, a socket that is half open) would leave the page waiting for ever, so the wait has
// an end: the page is told when it is over and gives the turn up.
export const TURN_END_WAIT_MS = 6000;

export function createTurnWatchdog({
  setTimeoutImpl,
  clearTimeoutImpl,
  onStall,
  waitMs = TURN_END_WAIT_MS,
}) {
  let timer = null;
  const disarm = () => {
    if (timer === null) return;
    clearTimeoutImpl(timer);
    timer = null;
  };
  return {
    get armed() {
      return timer !== null;
    },
    // Starts the wait; arming again starts it over.
    arm() {
      disarm();
      timer = setTimeoutImpl(() => {
        timer = null;
        onStall();
      }, waitMs);
    },
    disarm,
  };
}
