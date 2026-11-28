"""The sign table is parsed once, not on every read-back and every spoken reply."""

from dataclasses import replace
from datetime import date

import pytest
from app.domain import readback
from app.domain.beneficiaries import load_roster
from app.domain.confirm import interpret_reply
from app.domain.correct import apply_command
from app.domain.danger import load_signs
from app.domain.extract import extract
from app.domain.readback import build_readback, reply_speech
from tests.support.clock import NOW

T = date(2026, 11, 28)
ROSTER = load_roster()
RED_TEXT = "बच्चे को झटके आ रहे हैं और बुखार है"


@pytest.fixture
def table_reads(monkeypatch):
    """The paths `load_signs` is called with, counted from an empty cache."""
    reads: list[object] = []
    real = readback.load_signs

    def counting(path=None):
        reads.append(path)
        return real(path)

    monkeypatch.setattr(readback, "load_signs", counting)
    readback._default_labels.cache_clear()
    return reads


def _reply(prev, text, visit_type="newborn"):
    old = extract(prev, NOW, visit_type, ROSTER)
    command = interpret_reply(text, old, allow_confirm=True, roster=ROSTER)
    return reply_speech(command, apply_command(old, command), T)


def test_many_read_backs_read_the_sign_table_once(table_reads):
    record = extract(RED_TEXT, NOW, "newborn", ROSTER)
    texts = {build_readback(record, T).text for _ in range(5)}
    assert len(texts) == 1 and "ख़तरे का संकेत" in texts.pop()
    assert len(table_reads) == 1


def test_read_backs_and_spoken_replies_share_one_read(table_reads):
    record = extract(RED_TEXT, NOW, "newborn", ROSTER)
    build_readback(record, T)
    patched = _reply("वज़न ढाई किलो", "नहीं बच्चे को झटके आ रहे हैं")
    asked = _reply("फॉलो अप कल", "नहीं")
    assert patched == "ख़तरे का संकेत: बच्चे को झटके।"
    assert asked == readback.FIXED_PHRASES["correct.unclear"]
    assert len(table_reads) == 1


def test_a_table_passed_in_is_used_and_not_cached(table_reads):
    record = extract(RED_TEXT, NOW, "newborn", ROSTER)
    table = load_signs()
    assert build_readback(record, T, table) == build_readback(record, T)
    relabelled = replace(
        table,
        signs=tuple(replace(sign, label_hi=f"[{sign.id}]") for sign in table.signs),
    )
    own = build_readback(record, T, relabelled).text
    assert "[" in own and "[" not in build_readback(record, T).text


def test_the_cached_labels_are_read_only():
    labels = readback._default_labels()
    assert labels and all(isinstance(value, str) for value in labels.values())
    with pytest.raises(TypeError):
        labels["NB_CONVULSION"] = "x"  # type: ignore[index]
    assert labels is readback._default_labels()
