"""Readiness registry, session counter and memory reading (canonical contract C8)."""

from __future__ import annotations

import os
import resource
import sys
import threading
from pathlib import Path
from typing import Literal

ComponentState = Literal["loading", "ready", "degraded", "unavailable", "off"]

# The probe routes answer HEAD like GET, so `curl -I` and `wget --spider` see the same status.
PROBE_METHODS = ("GET", "HEAD")
BYTES_PER_MB = 1024 * 1024
STATM_PATH = Path("/proc/self/statm")
RESIDENT_PAGES_FIELD = 1
USABLE_STATES: frozenset[ComponentState] = frozenset({"ready", "degraded"})


class ReadinessRegistry:
    """Tracks the state of each component. A required component must be usable for readiness."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[str, ComponentState] = {}
        self._required: dict[str, bool] = {}

    def register(self, name: str, *, required: bool) -> None:
        with self._lock:
            self._states[name] = "loading"
            self._required[name] = required

    def set_state(self, name: str, state: ComponentState) -> None:
        with self._lock:
            if name not in self._states:
                raise KeyError(name)
            self._states[name] = state

    def snapshot(self) -> dict[str, ComponentState]:
        with self._lock:
            return dict(self._states)

    def is_ready(self) -> bool:
        with self._lock:
            return all(
                self._states[name] in USABLE_STATES
                for name, required in self._required.items()
                if required
            )


class SessionCounter:
    """Counts live speech sessions so the server can refuse any beyond its limit."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._count = 0

    @property
    def count(self) -> int:
        with self._lock:
            return self._count

    def try_acquire(self, limit: int) -> bool:
        with self._lock:
            if self._count >= limit:
                return False
            self._count += 1
            return True

    def release(self) -> None:
        with self._lock:
            if self._count <= 0:
                raise ValueError("release() called with no session held")
            self._count -= 1


def current_rss_mb() -> float:
    """Resident memory of this process in megabytes."""
    if sys.platform.startswith("linux") and STATM_PATH.exists():
        resident_pages = int(STATM_PATH.read_text().split()[RESIDENT_PAGES_FIELD])
        return resident_pages * os.sysconf("SC_PAGE_SIZE") / BYTES_PER_MB
    # macOS reports ru_maxrss in bytes (the peak, which is the best the platform offers here).
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / BYTES_PER_MB
