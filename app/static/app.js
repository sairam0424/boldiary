"use strict";

const POLL_MS = 1000;
const READY_TEXT = "सब कुछ तैयार है";

async function pollHealth() {
  const status = document.getElementById("status");
  const engine = document.getElementById("engine-status");
  try {
    const response = await fetch("/healthz", { cache: "no-store" });
    const health = await response.json();
    status.dataset.state = "idle";
    engine.dataset.stt = health.stt;
    engine.dataset.tts = health.tts;
    if (health.stt !== "loading") {
      engine.textContent = READY_TEXT;
    }
  } catch (error) {
    console.warn("health check failed, will retry", error);
  }
}

async function tick() {
  await pollHealth();
  window.setTimeout(tick, POLL_MS);
}

tick();
