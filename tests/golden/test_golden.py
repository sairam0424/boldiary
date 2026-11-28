import pytest
from tests.support.golden import load_cases, run_case

CASES = load_cases()
assert len(CASES) >= 50, f"{len(CASES)} golden files"


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_golden_case(case):
    assert run_case(case).failures == []
