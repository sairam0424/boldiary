"""The owner's recorded voice must never reach git or a Docker image.

`scripts/record_fixture.sh` writes `fixtures/real/<name>.wav` on the host. A voice is a biometric
identifier, so a plain `git add` must not take it and the image build must not copy it. Both ignore
files are read as plain text: the test image has no `.git`, so nothing here calls git.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VOICE_RULE = "fixtures/real/*.wav"
# Rules that would also drop fixtures/real/manifest.json, which the unit tests read inside the image.
WHOLE_FOLDER_RULES = ("fixtures/real", "fixtures/real/", "fixtures/real/*", "/fixtures/real/")


def _lines(name: str) -> list[str]:
    """Every stripped line of an ignore file. A missing file fails inside a checkout; the test
    image copies no ignore files and has no `.git`, so there the test is skipped."""
    path = ROOT / name
    if not path.exists() and not (ROOT / ".git").exists():
        pytest.skip(f"{name} is not copied into the test image")
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]


def _rules(name: str) -> list[str]:
    return [line for line in _lines(name) if line and not line.startswith("#")]


@pytest.mark.parametrize("name", [".gitignore", ".dockerignore"])
def test_the_recorded_voice_clips_are_ignored(name: str) -> None:
    assert VOICE_RULE in _rules(name)


def test_the_gitignore_rule_has_a_comment_saying_why() -> None:
    lines = _lines(".gitignore")
    at = lines.index(VOICE_RULE)
    assert at > 0 and lines[at - 1].startswith("#"), "the rule needs a one-line comment above it"
    assert "voice" in lines[at - 1].lower()


def test_the_dockerignore_keeps_the_manifest_the_unit_tests_read() -> None:
    rules = _rules(".dockerignore")
    assert not [rule for rule in rules if rule in WHOLE_FOLDER_RULES], rules
