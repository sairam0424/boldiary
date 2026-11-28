import time
from datetime import UTC, date, datetime

import pytest
from app.domain.dates import IST, find_dates, to_ist, today_ist
from app.domain.normalize import normalize, tokenize
from tests.support.clock import NOW


def run(text, role, now=NOW):
    return find_dates(tokenize(normalize(text)), now, role)


# NOW is Saturday 28 Nov 2026 at 14:30 IST.
FUTURE = [
    ("कल", (2026, 11, 29)),
    ("परसों", (2026, 11, 30)),
    ("नरसों", (2026, 12, 1)),
    ("तीन दिन बाद", (2026, 12, 1)),
    ("दो हफ्ते बाद", (2026, 12, 12)),
    ("एक महीने बाद", (2026, 12, 28)),
    ("बुधवार", (2026, 12, 2)),
    ("रविवार", (2026, 11, 29)),
]


@pytest.mark.parametrize("text,want", FUTURE)
def test_future(text, want):
    h = run(text, "future")[0]
    assert h.value == date(*want) and not h.uncertain


def test_future_own_weekday():
    h = run("शनिवार", "future")[0]
    assert h.value == date(2026, 12, 5) and h.uncertain  # today's weekday = +7, uncertain


@pytest.mark.parametrize("text", ["आज", "पिछले हफ्ते", "शून्य दिन बाद", "चार सौ दिन बाद"])
def test_future_rejected(text):
    h = run(text, "future")[0]
    assert h.value is None and h.uncertain


VISIT = [
    ("आज", (2026, 11, 28), False),
    ("कल", (2026, 11, 27), False),
    ("परसों", (2026, 11, 26), False),
    ("नरसों", (2026, 11, 25), False),
    ("तीन दिन पहले", (2026, 11, 25), False),
    ("बुधवार", (2026, 11, 25), False),
    ("शनिवार", (2026, 11, 21), True),
]


@pytest.mark.parametrize("text,want,unsure", VISIT)
def test_visit(text, want, unsure):
    h = run(text, "visit")[0]
    assert h.value == date(*want) and h.uncertain is unsure


def test_span():
    c = normalize("तीन दिन बाद फिर आना है")
    h = find_dates(tokenize(c), NOW, "future")[0]
    assert c[h.start : h.end] == "तीन दिन बाद"


def test_ist_boundary(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        now = datetime(2026, 11, 29, 19, 0, tzinfo=UTC)  # 00:30 IST on 30 Nov
        assert now.date() == date(2026, 11, 29) and today_ist(now) == date(2026, 11, 30)
        assert find_dates(tokenize("परसों"), now, "future")[0].value == date(2026, 12, 2)
    finally:
        monkeypatch.undo()
        time.tzset()


def test_naive_rejected():
    with pytest.raises(ValueError):
        to_ist(datetime(2026, 11, 28, 14, 30))


def test_to_ist_converts_other_offsets():
    moment = to_ist(datetime(2026, 11, 29, 19, 0, tzinfo=UTC))
    assert (moment.day, moment.hour, moment.minute) == (30, 0, 30) and moment.tzinfo is IST


FUTURE_WEEKDAYS = [
    ("सोमवार", (2026, 11, 30)),
    ("मंगलवार", (2026, 12, 1)),
    ("गुरुवार", (2026, 12, 3)),
    ("बृहस्पतिवार", (2026, 12, 3)),
    ("वीरवार", (2026, 12, 3)),
    ("शुक्रवार", (2026, 12, 4)),
    ("इतवार", (2026, 11, 29)),
]


@pytest.mark.parametrize("text,want", FUTURE_WEEKDAYS)
def test_future_weekday_spellings(text, want):
    h = run(text, "future")[0]
    assert h.value == date(*want) and not h.uncertain


VISIT_WEEKDAYS = [
    ("सोमवार", (2026, 11, 23)),
    ("मंगलवार", (2026, 11, 24)),
    ("गुरुवार", (2026, 11, 26)),
    ("शुक्रवार", (2026, 11, 27)),
    ("रविवार", (2026, 11, 22)),
]


@pytest.mark.parametrize("text,want", VISIT_WEEKDAYS)
def test_visit_weekdays_look_back(text, want):
    h = run(text, "visit")[0]
    assert h.value == date(*want) and not h.uncertain


def test_digits_count_as_numbers():
    h = run("3 दिन बाद", "future")[0]
    assert h.value == date(2026, 12, 1) and not h.uncertain


def test_past_phrase_with_and_without_unit():
    with_unit = run("बीते महीने", "future")[0]
    assert with_unit.value is None and with_unit.uncertain
    assert (with_unit.start_tok, with_unit.end_tok) == (0, 2)
    bare = run("पिछले", "future")[0]
    assert bare.value is None and bare.uncertain and (bare.start_tok, bare.end_tok) == (0, 1)


def test_year_bound_is_inclusive():
    last = run("तीन सौ पैंसठ दिन बाद", "future")[0]
    assert last.value == date(2027, 11, 28) and not last.uncertain
    over = run("तीन सौ छियासठ दिन बाद", "future")[0]
    assert over.value is None and over.uncertain


def test_fractional_units():
    exact = run("डेढ़ महीने बाद", "future")[0]  # 1.5 x 30 = 45 whole days
    assert exact.value == date(2027, 1, 12) and not exact.uncertain
    half_day = run("डेढ़ हफ्ते बाद", "future")[0]  # 10.5 days is not a date
    assert half_day.value is None and half_day.uncertain


@pytest.mark.parametrize(
    "text,role",
    [
        ("दस हज़ार दिन बाद", "future"),
        ("99999999999 दिन बाद", "future"),
        ("99999999999 दिन पहले", "visit"),
    ],
)
def test_huge_counts_are_rejected_not_crashed(text, role):
    h = run(text, role)[0]
    assert h.value is None and h.uncertain


def test_roles_do_not_borrow_each_other():
    assert run("तीन दिन पहले", "future") == []
    assert run("तीन दिन बाद", "visit") == []


def test_hit_positions_and_role():
    tokens = tokenize(normalize("फिर तीन दिन बाद आना"))
    h = find_dates(tokens, NOW, "future")[0]
    assert (h.start_tok, h.end_tok, h.role) == (1, 4, "future")
    assert (tokens[h.start_tok].start, tokens[h.end_tok - 1].end) == (h.start, h.end)


def test_scan_is_left_to_right_without_overlap():
    hits = run("आज आए थे और तीन दिन बाद फिर आना और बुधवार", "future")
    assert [h.value for h in hits] == [None, date(2026, 12, 1), date(2026, 12, 2)]
    assert all(a.end_tok <= b.start_tok for a, b in zip(hits, hits[1:], strict=False))
