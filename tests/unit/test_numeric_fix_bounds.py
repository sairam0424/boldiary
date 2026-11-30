"""The BP fix panel's bounds are the ones the server's reader accepts.

The page checks the two numbers before it sends `BP 150/100` through the typed-reply route. The limits it
checks live in `app/static/modules/numeric-fix.js`; the limits the server applies are the private
constants of `app/domain/bp.py`. This test reads both, so one cannot move without the other, and it runs
the real reply reader on the edge pairs: a pair the page lets through is a pair the server patches, and a
pair the page refuses is one the server would refuse too.
"""

from __future__ import annotations

import re
from itertools import product
from pathlib import Path

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.bp import _DIA_RANGE, _SYS_RANGE
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract
from app.domain.schema import BP
from tests.support.clock import NOW

MODULE = Path(__file__).resolve().parents[2] / "app" / "static" / "modules" / "numeric-fix.js"
ROSTER = load_roster()
RECORD = extract("लक्ष्मी देवी की आज एएनसी जाँच की", NOW, "antenatal", ROSTER)


def _bound(name: str) -> int:
    found = re.findall(rf"^export const {name} = (\d+);$", MODULE.read_text(encoding="utf-8"), re.M)
    assert len(found) == 1, f"{name} is not declared once as a plain number in numeric-fix.js"
    return int(found[0])


def _page_bounds() -> tuple[tuple[int, int], tuple[int, int]]:
    return (_bound("SYS_MIN"), _bound("SYS_MAX")), (_bound("DIA_MIN"), _bound("DIA_MAX"))


def _page_accepts(sys_value: int, dia_value: int) -> bool:
    """The page's rule: each number inside its range, and the upper one greater than the lower."""
    (sys_min, sys_max), (dia_min, dia_max) = _page_bounds()
    return (
        sys_min <= sys_value <= sys_max
        and dia_min <= dia_value <= dia_max
        and sys_value > dia_value
    )


def _reply(sys_value: int, dia_value: int):
    command = interpret_reply(
        f"BP {sys_value}/{dia_value}", RECORD, allow_confirm=True, roster=ROSTER
    )
    return command, apply_command(RECORD, command)


def test_the_page_bounds_equal_the_domain_ranges() -> None:
    assert _page_bounds() == (_SYS_RANGE, _DIA_RANGE)


def _edge_pairs() -> list[tuple[int, int]]:
    (sys_min, sys_max), (dia_min, dia_max) = _page_bounds()
    sys_values = (sys_min - 1, sys_min, sys_min + 1, 120, sys_max - 1, sys_max, sys_max + 1)
    dia_values = (dia_min - 1, dia_min, dia_min + 1, 80, dia_max - 1, dia_max, dia_max + 1)
    ties = [(value, value) for value in (dia_min, 100, dia_max)]
    nearly = [(101, 100), (100, 101), (dia_max + 1, dia_max), (dia_max, dia_max + 1)]
    return sorted(set(product(sys_values, dia_values)) | set(ties) | set(nearly))


@pytest.mark.parametrize(("sys_value", "dia_value"), _edge_pairs())
def test_the_server_patches_exactly_the_pairs_the_page_lets_through(
    sys_value: int, dia_value: int
) -> None:
    command, new = _reply(sys_value, dia_value)
    patched = command.kind is CommandKind.PATCH and "bp" in command.patch
    assert patched == _page_accepts(sys_value, dia_value), f"BP {sys_value}/{dia_value}"
    if patched:
        assert new.bp.value == BP(sys=sys_value, dia=dia_value)


def test_a_fixed_number_is_certain_and_labelled_as_a_correction() -> None:
    _, new = _reply(150, 100)
    assert new.bp.value == BP(sys=150, dia=100)
    assert new.bp.uncertain is False
    assert new.bp.origin == "correction"
