import re

import pytest
from app.voice.pronounce import PRONUNCIATIONS, to_spoken

LATIN_OR_DIGIT = re.compile(r"[A-Za-z0-9]")

SAMPLES = (
    "BP 140/90",
    "वज़न 2.7 kg",
    "तापमान 36.8 °C",
    "PHC भेजा, ANM को बताइए",
    "700 g",
    "50%",
    "follow-up",
    "१२०",
    "21",
    "ORS दीजिए, Hb 9.5",
    "10000 और 12345 रुपये",
)


@pytest.mark.parametrize(
    "n,words",
    [(21, "इक्कीस"), (29, "उनतीस"), (76, "छिहत्तर"), (99, "निन्यानवे"), (120, "एक सौ बीस")],
)
def test_digits(n, words):
    assert to_spoken(str(n)) == words


def test_bp():
    assert to_spoken("BP 140/90") == "बी पी एक सौ चालीस बटा नब्बे"


def test_decimals():
    assert to_spoken("वज़न 2.7 kg") == "वज़न दो दशमलव सात किलो"
    assert to_spoken("तापमान 36.8 °C") == "तापमान छत्तीस दशमलव आठ डिग्री सेल्सियस"


def test_acronyms():
    assert to_spoken("PHC भेजा, ANM को बताइए") == "पी एच सी भेजा, ए एन एम को बताइए"


def test_units_only_standalone():
    assert to_spoken("700 g") == "सात सौ ग्राम"
    assert to_spoken("gram") == "gram"
    assert to_spoken("50%") == "पचास प्रतिशत"
    assert to_spoken("follow-up") == "फॉलो अप"
    assert to_spoken("36°C") == "छत्तीस डिग्री सेल्सियस"
    assert to_spoken("x-ANM") == "x-ANM"


def test_devanagari_digits():
    assert to_spoken("१२०") == "एक सौ बीस"


def test_idempotent_and_no_latin():
    for key in PRONUNCIATIONS:
        once = to_spoken(key)
        assert to_spoken(once) == once
        assert not LATIN_OR_DIGIT.search(once), key
    for sample in SAMPLES:
        once = to_spoken(sample)
        assert to_spoken(once) == once
        assert not LATIN_OR_DIGIT.search(once), sample
