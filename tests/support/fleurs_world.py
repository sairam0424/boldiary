"""A fake FLEURS-shaped dataset for the external-set CLI tests: three silent clips, no socket.

The three sentences are golden blood-pressure cases. ``World`` writes a manifest for them and
serves the archive and the transcripts through an injected opener that counts its calls.
"""

import hashlib
import io
import json
import tarfile
import urllib.error
import wave
from pathlib import Path

from scripts.eval_external import main

REVISION = "c" * 40
BASE = f"https://huggingface.co/datasets/x/y/resolve/{REVISION}/data/hi_in"
SAID = {
    "a.wav": "बीपी एक सौ बीस बटा अस्सी है",
    "b.wav": "बीपी 120 बटा 80",
    "c.wav": "बीपी एक सौ बीस बटा अस्सी है",
}


def wav_bytes(seconds: float) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(bytes(int(16000 * seconds) * 2))
    return buffer.getvalue()


def make_archive() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for number, clip in enumerate(SAID, start=1):
            data = wav_bytes(number / 2)
            info = tarfile.TarInfo(f"test/{clip}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def make_tsv() -> bytes:
    rows = [
        f"{n}\t{clip}\t{text}\t{text}\ttok\t8000\tMALE\n"
        for n, (clip, text) in enumerate(SAID.items())
    ]
    return "".join(rows).encode("utf-8")


class World:
    """The fake dataset, its manifest on disk, and an opener that serves it and counts calls."""

    def __init__(self, tmp_path: Path) -> None:
        self.served = {f"{BASE}/audio/test.tar.gz": make_archive(), f"{BASE}/test.tsv": make_tsv()}
        files = [
            {
                "name": name,
                "url": f"{BASE}/{name}",
                "bytes": len(self.served[f"{BASE}/{name}"]),
                "sha256": hashlib.sha256(self.served[f"{BASE}/{name}"]).hexdigest(),
            }
            for name in ("audio/test.tar.gz", "test.tsv")
        ]
        manifest = {
            "dataset": "x/y",
            "config": "hi_in",
            "split": "test",
            "revision": REVISION,
            "license_note": "fake",
            "files": files,
            "clip_ids": sorted(SAID),
            "clip_count": len(SAID),
        }
        self.manifest = tmp_path / "manifest.json"
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.cache = tmp_path / "cache" / "fleurs"
        self.calls: list[str] = []
        self.offline = False

    def opener(self, url: str) -> io.BytesIO:
        self.calls.append(url)
        if self.offline:
            raise urllib.error.URLError("no route to host")
        return io.BytesIO(self.served[url])

    def args(self) -> list[str]:
        return ["--manifest", str(self.manifest), "--cache", str(self.cache)]

    def fetch(self) -> int:
        return main(["fetch", *self.args()], opener=self.opener)
