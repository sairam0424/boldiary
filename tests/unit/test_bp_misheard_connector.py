"""A misheard connector between the two blood-pressure numbers still gives an (uncertain) reading.

Found at the merge of the G3 fix lanes: the speech engine heard the demo sentence "बीपी एक सौ पचास
बटा सौ" as "... बता सौ", and the rewritten reader dropped the blood pressure from the record.
"""

import pytest
from app.domain.extract import extract
from tests.support.clock import NOW

DEMO_HEARD = (
    "लक्ष्मी देवी किया आज एनसी जांच की बीपी एक सौ पचास बता सौ तेज सिरदर्द है और "
    "धुंधला दिखता है पीएचसी भेजा फॉलो अप कल"
)


def read(text):
    record = extract(text, NOW, "antenatal")
    value = record.bp.value
    return record, (None if value is None else (value.sys, value.dia))


@pytest.mark.parametrize("word", ["बता", "बाटा", "बटे", "बाय"])
def test_a_misheard_connector_reads_the_pair_but_marks_it_uncertain(word):
    record, pair = read(f"बीपी एक सौ पचास {word} सौ है")
    assert pair == (150, 100)
    assert record.bp.uncertain is True
    assert word in (record.bp.source_quote or "")


def test_the_demo_sentence_as_the_engine_hears_it_keeps_its_bp_and_the_alert():
    record, pair = read(DEMO_HEARD)
    assert pair == (150, 100)
    assert "ANC_HIGH_BP" in {flag.code for flag in record.danger_signs}


def test_the_correctly_heard_connector_stays_certain():
    record, pair = read("बीपी एक सौ पचास बटा सौ है")
    assert pair == (150, 100)
    assert record.bp.uncertain is False


@pytest.mark.parametrize("text", ["बीपी एक सौ पचास और सौ है", "बीपी एक सौ पचास फिर सौ है"])
def test_an_ordinary_word_between_two_numbers_is_not_a_connector(text):
    _, pair = read(text)
    assert pair is None
