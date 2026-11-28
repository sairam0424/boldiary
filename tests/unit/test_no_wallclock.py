from pathlib import Path

import pytest

DOMAIN_DIR = Path(__file__).resolve().parents[2] / "app" / "domain"

# Built by concatenation so that this file never contains a needle itself.
NEEDLES = (
    "datetime" + ".now(",
    "date" + ".today(",
    "utc" + "now(",
    "time" + ".time(",
    "time" + ".localtime(",
)


def domain_sources():
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(DOMAIN_DIR.glob("*.py"))}


def test_domain_sources_are_found():
    assert "dates.py" in domain_sources()


@pytest.mark.parametrize("needle", NEEDLES)
def test_domain_code_never_reads_the_wall_clock(needle):
    offenders = [name for name, source in domain_sources().items() if needle in source]
    assert offenders == []
