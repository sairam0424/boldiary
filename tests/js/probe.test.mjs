import assert from "node:assert/strict";
import { test } from "node:test";
import { mapMicError, probeMic } from "../../app/static/modules/probe.js";

test("an insecure page or a missing mediaDevices object cannot use the microphone", () => {
  const expected = { ok: false, reasonKey: "mic.insecure" };
  assert.deepEqual(
    probeMic({ isSecureContext: false, mediaDevices: {} }),
    expected,
  );
  assert.deepEqual(
    probeMic({ isSecureContext: true, mediaDevices: undefined }),
    expected,
  );
});

test("a secure page with getUserMedia can use the microphone", () => {
  assert.deepEqual(
    probeMic({ isSecureContext: true, mediaDevices: { getUserMedia() {} } }),
    { ok: true, reasonKey: null },
  );
});

test("a refused permission maps to mic.denied", () => {
  assert.deepEqual(mapMicError({ name: "NotAllowedError" }), {
    key: "mic.denied",
    state: "mic-blocked",
  });
});

test("a missing device maps to mic.no_device", () => {
  assert.deepEqual(mapMicError({ name: "NotFoundError" }), {
    key: "mic.no_device",
    state: "mic-blocked",
  });
});

test("a microphone in use elsewhere maps to mic.busy", () => {
  for (const name of ["NotReadableError", "AbortError"]) {
    assert.deepEqual(mapMicError({ name }), {
      key: "mic.busy",
      state: "mic-blocked",
    });
  }
});

test("every other failure maps to mic.error", () => {
  for (const name of ["WorkletError", "OverconstrainedError", "SomethingNew"]) {
    assert.deepEqual(mapMicError({ name }), {
      key: "mic.error",
      state: "mic-blocked",
    });
  }
});

test("a missing or nameless error still maps to mic.error", () => {
  assert.deepEqual(mapMicError(undefined), {
    key: "mic.error",
    state: "mic-blocked",
  });
  assert.deepEqual(mapMicError({}), { key: "mic.error", state: "mic-blocked" });
});
