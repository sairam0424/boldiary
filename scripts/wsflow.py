"""Stream a 16 kHz mono WAV through /ws/stt like the browser does (C1).
Usage: python scripts/wsflow.py CLIP.wav [ws://127.0.0.1:3000/ws/stt]
Exit 0 only when the server sends a turn_end with non-empty text."""

import json
import sys
import time
import wave

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

FRAME_BYTES = 3200  # 100 ms of s16le mono at 16 kHz


def wav_pcm(path: str) -> bytes:
    with wave.open(path, "rb") as w:
        shape = (w.getframerate(), w.getnchannels(), w.getsampwidth())
        if shape != (16000, 1, 2):
            raise ValueError(f"need 16 kHz mono 16-bit PCM, got (rate, channels, bytes) {shape}")
        return w.readframes(w.getnframes())


def turn_alts(result: dict) -> list[str]:
    """The other hypotheses (N-best) a run_clip result's turn_end carries; [] when it has none."""
    alts = (result.get("turn_end") or {}).get("alts")
    if not isinstance(alts, list):
        return []
    return [alt for alt in alts if isinstance(alt, str) and alt]


def _take(out: dict, msg: dict) -> None:
    kind = msg.get("t")
    if kind == "ready":
        out["ready"] = msg
    elif kind == "partial":
        out["partials"].append(msg)
    elif kind == "final":
        out["finals"].append(msg)
    elif kind == "turn_end":
        out["turn_end"] = msg
    elif kind == "error":
        out["error"] = msg


def _drain(ws, out: dict) -> None:
    while True:
        try:
            _take(out, json.loads(ws.recv(timeout=0.001)))
        except (TimeoutError, ConnectionClosed):
            return


def run_clip(url, wav_path, *, mode="report", pad_s=2.0, pace_s=0.0, timeout_s=60.0) -> dict:
    pcm = wav_pcm(wav_path) + bytes(int(16000 * pad_s) * 2)
    pcm += bytes(-len(pcm) % FRAME_BYTES)
    out = {"ready": None, "partials": [], "finals": [], "turn_end": None, "error": None}
    deadline = time.monotonic() + timeout_s
    with connect(url, open_timeout=10, max_size=None) as ws:
        ws.send(json.dumps({"t": "hello", "v": 1, "rate": 16000}))
        ws.send(json.dumps({"t": "turn", "mode": mode}))
        try:
            for i in range(0, len(pcm), FRAME_BYTES):
                ws.send(pcm[i : i + FRAME_BYTES])
                _drain(ws, out)
                if out["turn_end"] or out["error"]:
                    break
                time.sleep(pace_s)
            ws.send(json.dumps({"t": "end_turn"}))
            while not (out["turn_end"] or out["error"]):
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"no turn_end within {timeout_s} s")
                _take(out, json.loads(ws.recv(timeout=left)))
        except ConnectionClosed:
            _drain(ws, out)
            if not (out["turn_end"] or out["error"]):
                raise
    return out


def main(argv: list) -> int:
    if len(argv) < 2:
        print("usage: wsflow.py CLIP.wav [WS_URL]", file=sys.stderr)
        return 2
    res = run_clip(argv[2] if len(argv) > 2 else "ws://127.0.0.1:3000/ws/stt", argv[1])
    print(json.dumps(res["turn_end"] or res["error"], ensure_ascii=False))
    return 0 if res["turn_end"] and res["turn_end"].get("text") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
