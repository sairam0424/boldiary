import json
from pathlib import Path

import pytest
from app.domain.danger import bp_flag, detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import WordConf, normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
STATUS = "[assumption: needs clinician review]"


def detect(text, vt, conf=None):
    c = normalize(text)
    return detect_danger(c, tokenize(c, conf), vt, SIGNS, LEX)


def flags(text, vt, conf=None):
    return {f.code: f.level for f in detect(text, vt, conf).flags}


def reasons(text, vt, conf=None):
    return {f.code: f.reason for f in detect(text, vt, conf).flags}


FLAG_ROWS = [
    ("बुखार नहीं है", "antenatal", {}),
    ("बुखार नहीं है लेकिन खून आ रहा है", "antenatal", {"ANC_BLEEDING": "red"}),
    ("खून नहीं रुक रहा", "antenatal", {"ANC_BLEEDING": "red"}),  # inh phrase masks the negator
    ("पानी निकल गया है पेट में दर्द नहीं है", "antenatal", {"ANC_WATER_LEAKING": "red"}),
    ("सिरदर्द नहीं है पर धुंधला दिखता है", "antenatal", {"ANC_HEADACHE_VISION": "red"}),
    ("पिछले हफ्ते बुखार था", "antenatal", {"ANC_FEVER": "check"}),
    ("बुखार नहीं था", "antenatal", {"ANC_FEVER": "check"}),  # negated + past is never hidden
    ("खून की जाँच कराई", "antenatal", {}),
    ("इस दौरान बुखार नहीं है", "antenatal", {}),  # दौरा must not match दौरान
    (
        "झटके",
        None,
        {"ANC_FITS": "red", "NB_CONVULSION": "red", "CH_CONVULSION": "red"},
    ),  # unknown type = every type
    ("बच्चे को झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "red"}),
    ("बुखार एक दो तीन चार पाँच नहीं", "antenatal", {"ANC_FEVER": "check"}),  # negator 6 away
    ("लोही आवै", "antenatal", {"ANC_BLEEDING": "check"}),  # dialect form [assumption]
    ("बच्चा दूध नहीं पी रहा", "newborn", {"NB_NOT_FEEDING": "red"}),
    ("बच्चा पानी नहीं पी पा रहा", "child", {"CH_CANNOT_DRINK": "red"}),
    ("बच्चे का बदन ठंडा है", "newborn", {"NB_COLD_OR_FEVER": "red"}),
]


@pytest.mark.parametrize("text,vt,want", FLAG_ROWS)
def test_flags(text, vt, want):
    assert flags(text, vt) == want


NEG_ROWS = [
    ("बुखार और खांसी नहीं है", {"fever", "cough"}, set()),
    ("बुखार खांसी नहीं है", {"fever", "cough"}, set()),
    ("बुखार है खांसी नहीं है", {"cough"}, {"fever"}),
    ("बुखार नहीं है लेकिन खांसी है", {"fever"}, {"cough"}),
]


@pytest.mark.parametrize("text,neg,pos", NEG_ROWS)
def test_negation_scope(text, neg, pos):
    s = detect(text, "antenatal").symptoms
    assert {x.id for x in s if x.negated} == neg and {x.id for x in s if not x.negated} == pos


def test_low_confidence():
    assert flags("बुखार", "antenatal", [WordConf("बुखार", 0.4)]) == {"ANC_FEVER": "check"}


@pytest.mark.parametrize(
    "s,d,level",
    [
        (139, 89, None),
        (140, 80, "check"),
        (120, 90, "check"),
        (140, 90, "check"),
        (160, 110, "check"),
    ],
)
def test_bp_flag(s, d, level):
    h = bp_flag(s, d, "q", "antenatal")
    assert (h.level if h else None) == level


def test_bp_flag_not_for_newborn():
    assert bp_flag(150, 100, "q", "newborn") is None


def test_bp_flag_content_and_unknown_type():
    hit = bp_flag(150, 100, "डेढ़ सौ", None)
    assert hit is not None and hit.code == "ANC_HIGH_BP" and hit.source_quote == "डेढ़ सौ"
    assert hit.sources == ("S1",) and hit.reason == ""


def test_sign_table():
    assert (
        len(SIGNS.signs) == 25 and len({s.id for s in SIGNS.signs}) == 25 and SIGNS.status == STATUS
    )
    for s in SIGNS.signs:
        assert (
            s.lvl in {"red", "check"}
            and set(s.src) <= set(SIGNS.sources)
            and set(s.vt) <= {"antenatal", "newborn", "child", "other"}
            and (s.hi or s.inh or s.dia or s.rule)
        )


def test_every_sign_has_a_hindi_label_and_the_sources_are_urls():
    assert all(s.label_hi for s in SIGNS.signs)
    assert sorted(SIGNS.sources) == [f"S{i}" for i in range(7)]
    assert all(url.startswith("http") for url in SIGNS.sources.values())


def test_dialect_forms_are_only_ever_yellow():
    assert {s.id: s.dia for s in SIGNS.signs if s.dia} == {
        "ANC_BLEEDING": ("लोही आवै",),
        "ANC_FITS": ("झटका आवत बा",),
    }
    assert flags("झटका आवत बा", "antenatal") == {"ANC_FITS": "check"}
    assert reasons("लोही आवै", "antenatal") == {"ANC_BLEEDING": "dialect"}


# Every sign has at least one phrase that raises it for its own visit type (recall evidence).
def _first_phrase(sign):
    for phrase in (*sign.hi, *sign.inh):
        return phrase.replace("*", "")
    return None


@pytest.mark.parametrize("sign", [s for s in SIGNS.signs if not s.rule], ids=lambda s: s.id)
def test_each_sign_is_raised_by_its_own_phrase(sign):
    text = _first_phrase(sign)
    assert text is not None
    found = flags(text, sign.vt[0])
    assert sign.id in found
    assert found[sign.id] == ("check" if sign.lvl == "check" else "red")


# Hindi negation and tense, beyond the plan's rows.
EXTRA_ROWS = [
    ("बुखार नहीं उतर रहा", "antenatal", {"ANC_FEVER": "red"}),  # persistence: still present
    ("बुखार उतर नहीं रहा", "antenatal", {"ANC_FEVER": "red"}),
    ("बुखार कम नहीं हुआ", "antenatal", {"ANC_FEVER": "red"}),
    ("बुखार नहीं है नहीं", "antenatal", {"ANC_FEVER": "check"}),  # double negation: unclear
    ("नहीं बुखार है", "antenatal", {"ANC_FEVER": "check"}),  # leading negator: a correction mark
    ("न बुखार है न खांसी", "antenatal", {}),  # neither fever nor cough: the second न negates
    ("बिना बुखार के", "antenatal", {"ANC_FEVER": "check"}),
    ("बुखार है", "antenatal", {"ANC_FEVER": "red"}),
    ("बुखार था", "antenatal", {"ANC_FEVER": "check"}),
    ("पहले बुखार नहीं है", "antenatal", {"ANC_FEVER": "check"}),
    ("बुखार नहीं है और खून आ रहा है", "antenatal", {"ANC_BLEEDING": "red"}),
    ("खून आ रहा है बुखार नहीं है", "antenatal", {"ANC_BLEEDING": "red"}),
    ("बुखार नहीं है मगर पेट में तेज़ दर्द है", "antenatal", {"ANC_SEVERE_ABD_PAIN": "red"}),
    ("खून नहीं रुक रहा बुखार नहीं है", "antenatal", {"ANC_BLEEDING": "red"}),
    ("बुखार और खांसी और उल्टी नहीं है", "antenatal", {}),
    ("बुखार खून आ रहा है", "antenatal", {"ANC_FEVER": "red", "ANC_BLEEDING": "red"}),
    ("खून की कमी है", "antenatal", {}),  # look-alike (anaemia), blocked for bleeding
    ("बुखार नहीं है", "other", {}),
    ("बुखार है ना", "antenatal", {"ANC_FEVER": "red"}),  # a tag question is not a negation
    ("बुखार नहीं है ना", "antenatal", {}),
    ("बुखार ना हो", "antenatal", {}),
    ("बुखार है", "other", {"ANC_FEVER": "red", "NB_COLD_OR_FEVER": "red"}),
    ("बच्चा दूध नहीं पी रहा था", "newborn", {"NB_NOT_FEEDING": "check"}),
    ("बच्चा सुस्त है", "newborn", {"NB_LETHARGIC_LIMP": "red"}),
    ("बच्चा हिलता नहीं", "newborn", {"NB_LETHARGIC_LIMP": "red"}),
    ("फुंसी हैं", "newborn", {"NB_PUSTULES": "check"}),  # a sign whose level is "check"
    ("साँस नहीं ले रहा", "newborn", {"NB_BREATHING": "red"}),
]


@pytest.mark.parametrize("text,vt,want", EXTRA_ROWS)
def test_extra_negation_and_tense_rows(text, vt, want):
    assert flags(text, vt) == want


def test_reasons_are_reported():
    assert reasons("बुखार था", "antenatal") == {"ANC_FEVER": "past"}
    assert reasons("बुखार नहीं था", "antenatal") == {"ANC_FEVER": "negated_past"}
    assert reasons("बुखार", "antenatal", [WordConf("बुखार", 0.3)]) == {"ANC_FEVER": "low_conf"}
    assert reasons("बिना बुखार के", "antenatal") == {"ANC_FEVER": "negation_unclear"}
    assert reasons("बुखार है", "antenatal") == {"ANC_FEVER": ""}


def test_a_doubtfully_heard_negator_keeps_the_sign_visible():
    conf = [WordConf("बुखार", 0.9), WordConf("नहीं", 0.3), WordConf("है", 0.9)]
    assert reasons("बुखार नहीं है", "antenatal", conf) == {"ANC_FEVER": "negation_unclear"}
    sure = [WordConf("बुखार", 0.9), WordConf("नहीं", 0.9), WordConf("है", 0.9)]
    assert flags("बुखार नहीं है", "antenatal", sure) == {}


def test_a_doubtful_word_inside_an_inh_phrase_is_yellow():
    conf = [WordConf("खून", 0.9), WordConf("नहीं", 0.2), WordConf("रुक", 0.9)]
    assert flags("खून नहीं रुक रहा", "antenatal", conf) == {"ANC_BLEEDING": "check"}


def test_clear_negation_beats_a_far_unrelated_negator_in_another_clause():
    assert flags("दवा नहीं ली लेकिन खून आ रहा है", "antenatal") == {"ANC_BLEEDING": "red"}


def test_flag_content_quote_sources_and_order():
    text = "बुखार नहीं है लेकिन खून आ रहा है पर पानी निकल गया"
    result = detect(text, "antenatal")
    assert [f.code for f in result.flags] == ["ANC_BLEEDING", "ANC_WATER_LEAKING"]
    bleeding = result.flags[0]
    assert bleeding.source_quote == "खून आ" and bleeding.sources == ("S1", "S2")
    assert bleeding.reason == "" and text.count(bleeding.source_quote) == 1


def test_red_beats_check_and_one_flag_per_sign():
    result = detect("पिछले हफ्ते बुखार था अब फिर बुखार है", "antenatal")
    assert [(f.code, f.level) for f in result.flags] == [("ANC_FEVER", "red")]


def test_symptoms_list_negated_and_positive_mentions():
    s = {x.id: x for x in detect("बुखार नहीं है लेकिन खांसी है", "antenatal").symptoms}
    assert s["fever"].negated and not s["cough"].negated
    assert s["cough"].source_quote == "खांसी" and not s["cough"].uncertain
    past = {x.id: x for x in detect("बुखार था", "antenatal").symptoms}
    assert past["fever"].uncertain and not past["fever"].negated


def test_a_positive_mention_wins_over_a_negated_one():
    s = detect("बुखार नहीं है फिर बुखार है", "antenatal").symptoms
    assert [(x.id, x.negated) for x in s] == [("fever", False)]


def test_detect_on_empty_and_unrelated_text():
    assert detect("", "antenatal").flags == () and detect("", None).symptoms == ()
    assert detect("आज मौसम अच्छा है", None).flags == ()


def test_load_signs_rejects_a_bad_level(tmp_path: Path):
    path = tmp_path / "signs.json"
    row = {
        "id": "X",
        "vt": ["child"],
        "en": "x",
        "label_hi": "x",
        "hi": ["अ"],
        "src": [],
        "lvl": "blue",
    }
    path.write_text(json.dumps({"status": "s", "sources": {}, "signs": [row]}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_signs(path)
