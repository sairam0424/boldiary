"""A reply checks the union of the signs of the card category and of a spoken visit type.

Lane X5, finding 1 (narrow form): the saved visit type may be the spoken word, but the signs a reply
checks never shrink to it. With a card the card's category and the spoken type both apply; with no
card every sign is checked, whatever word was said first.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import interpret_reply
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CARDS = {"antenatal": "B01", "newborn": "B04", "child": "B08"}


def codes_added(text, say, selected_id=None):
    record = extract(text, NOW, None, ROSTER, None, selected_id)
    command = interpret_reply(say, record, allow_confirm=True, roster=ROSTER)
    return {flag.code for flag in command.added_flags}


@pytest.mark.parametrize("word", ["टीकाकरण हो गया", "पोषण आहार दिया", "नवजात की जाँच", "बच्चे की जाँच"])
@pytest.mark.parametrize(
    "card,say,code",
    [
        ("antenatal", "नहीं खून आ रहा है", "ANC_BLEEDING"),
        ("antenatal", "नहीं पानी निकल रहा है", "ANC_WATER_LEAKING"),
        ("antenatal", "नहीं बीपी 160/110", "ANC_HIGH_BP"),
        ("newborn", "नहीं बच्चे को झटके आ रहे हैं", "NB_CONVULSION"),
        ("child", "नहीं बच्चा पी नहीं रहा", "CH_CANNOT_DRINK"),
    ],
)
def test_the_card_category_signs_stay_checked_after_any_spoken_word(word, card, say, code):
    assert code in codes_added(word, say, CARDS[card])


@pytest.mark.parametrize("word", ["टीकाकरण हो गया", "नवजात की जाँच", "एएनसी विजिट"])
@pytest.mark.parametrize(
    "say,code",
    [
        ("नहीं खून आ रहा है", "ANC_BLEEDING"),
        ("नहीं पानी निकल रहा है", "ANC_WATER_LEAKING"),
        ("नहीं बच्चे को झटके आ रहे हैं", "NB_CONVULSION"),
        ("नहीं बच्चा पी नहीं रहा", "CH_CANNOT_DRINK"),
    ],
)
def test_with_no_card_every_sign_stays_checked_after_a_spoken_word(word, say, code):
    assert code in codes_added(word, say)


@pytest.mark.parametrize(
    "word,say,code",
    [
        ("नवजात की जाँच", "नहीं बच्चे को झटके आ रहे हैं", "NB_CONVULSION"),
        ("नवजात की जाँच", "नहीं खून आ रहा है", "PNC_HEAVY_BLEEDING"),
        ("टीकाकरण हो गया", "नहीं झटके आ रहे हैं", "CH_CONVULSION"),
    ],
)
def test_a_spoken_hint_still_adds_its_signs_to_the_card_signs(word, say, code):
    assert code in codes_added(word, say, CARDS["antenatal"])


def test_a_card_does_not_gain_signs_of_a_type_nobody_named():
    assert "NB_NOT_FEEDING" not in codes_added("आज की विजिट", "नहीं बच्चा दूध नहीं पी रहा", "B01")
