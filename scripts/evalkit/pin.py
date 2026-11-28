"""The pin of the sealed set: the sha256 and the case count committed beside the fixtures.

`fixtures/eval/nlu-sealed.sha256` is `sha256sum` text (`<64 hex>  <file name>`) with a `cases: N`
line. A file is checked by its bytes. The messages here hold digests (the first 12 characters) and
counts only: never a case, an id or a sentence, so a refusal can be printed anywhere.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN_FILE = ROOT / "fixtures" / "eval" / "nlu-sealed.sha256"
SHORT = 12  # characters of a digest that a message shows
_DIGEST = re.compile(r"([0-9a-f]{64})\s+\*?(\S+)")
_COUNT = re.compile(r"cases:\s*(\d+)")


class SealedPinError(ValueError):
    """The pin cannot be used, or a file does not match it; the message holds no case."""


@dataclass(frozen=True)
class Pin:
    name: str  # the file name the digest belongs to
    digest: str  # sha256, 64 lowercase hex characters
    cases: int | None  # the number of cases, None when the pin file does not say


def read_pin(path: Path) -> Pin:
    """The pin in `path`; `SealedPinError` when it cannot be read or holds no digest line."""
    try:
        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    except (OSError, UnicodeDecodeError) as error:
        raise SealedPinError(f"cannot read the pin file ({type(error).__name__})") from error
    digests = [m for line in lines if (m := _DIGEST.fullmatch(line))]
    if not digests:
        raise SealedPinError("the pin file holds no `<sha256>  <file name>` line")
    cases: int | None = None
    for line in lines:
        if line.startswith("cases:"):
            match = _COUNT.fullmatch(line)
            if match is None:
                raise SealedPinError("the cases line of the pin file is not a count")
            cases = int(match[1])
            break
    return Pin(digests[0][2], digests[0][1], cases)


def _count_cases(raw: bytes) -> int:
    try:
        return len(json.loads(raw.decode("utf-8"))["cases"])
    except (ValueError, KeyError, TypeError) as error:
        raise SealedPinError("the file matches the pin but is not a case set") from error


def check_set(path: Path, pin: Pin) -> str:
    """Refuse (`SealedPinError`) unless the file at `path` is the pinned one.

    Returns a note for a report, `sha256 <12 hex>, N cases`; it names neither the file nor a case.
    """
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise SealedPinError(f"cannot read the sealed set ({type(error).__name__})") from error
    digest = hashlib.sha256(raw).hexdigest()
    if digest != pin.digest:
        raise SealedPinError(
            f"the file does not match the pin: sha256 {digest[:SHORT]}, "
            f"the pin says {pin.digest[:SHORT]}"
        )
    if pin.cases is None:
        return f"sha256 {digest[:SHORT]}"
    found = _count_cases(raw)
    if found != pin.cases:
        raise SealedPinError(f"the file has {found} cases, the pin says {pin.cases}")
    return f"sha256 {digest[:SHORT]}, {found} cases"


def check_if_pinned(path: Path, pin_file: Path) -> str | None:
    """`check_set` when the file name is the pinned one; None when there is nothing to check.

    Nothing to check: the pin file does not exist, or it pins another file name. A pin file that
    exists but cannot be used is refused, so a broken pin never passes as no pin."""
    if not pin_file.exists():
        return None
    pin = read_pin(pin_file)
    return check_set(path, pin) if path.name == pin.name else None
