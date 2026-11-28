"""Negation scope, round two (lane X4): persistence verbs, bridge words, tag particles, बिना and
"neither ... nor". Each group is the CLASS the review found, with several variants, plus controls
that must not change: a fix that only raises more flags, or only hides more, fails one side.
"""

import json
from pathlib import Path

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def detect(text, vt):
    clean = normalize(text)
    return detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)


def flags(text, vt):
    return {f.code: f.level for f in detect(text, vt).flags}


def negated_symptoms(text, vt):
    return {s.id for s in detect(text, vt).symptoms if s.negated}


def red(*codes):
    return dict.fromkeys(codes, "red")


# --- finding 5: a sign that has not gone away is present ----------------------------------------

PERSISTS_ROWS = [
    ("बुखार नहीं टूट रहा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं छोड़ रहा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं गिर रहा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं सुधर रहा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं ढल रहा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं बढ़ रहा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं टूटा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं छूटा", "antenatal", "ANC_FEVER"),
    ("बुखार नहीं सुधरा", "antenatal", "ANC_FEVER"),
    ("सूजन नहीं बैठ रही", "antenatal", "ANC_SWELLING"),
    ("सूजन नहीं बैठी", "antenatal", "ANC_SWELLING"),
    ("सूजन नहीं ढल रही", "antenatal", "ANC_SWELLING"),
    ("बच्चे का बुखार नहीं टूट रहा", "newborn", "NB_COLD_OR_FEVER"),
    ("बच्चे का बुखार नहीं छोड़ रहा", "newborn", "NB_COLD_OR_FEVER"),
    ("बुखार टूट नहीं रहा", "antenatal", "ANC_FEVER"),  # control: the reverse order was right
]


@pytest.mark.parametrize("text,vt,code", PERSISTS_ROWS)
def test_a_negated_verb_other_than_the_signs_own_means_the_sign_persists(text, vt, code):
    assert flags(text, vt) == red(code)


OCCURRENCE_CONTROLS = [  # the sign's own verbs: "no fever coming", "no bleeding flowing"
    ("बुखार नहीं है", "antenatal"),
    ("बुखार नहीं आ रहा", "antenatal"),
    ("बुखार नहीं आया", "antenatal"),
    ("बुखार नहीं हुआ", "antenatal"),
    ("खून नहीं बह रहा", "antenatal"),
    ("खून नहीं निकल रहा", "antenatal"),
    ("दौरे नहीं पड़ रहे", "antenatal"),
    ("सूजन नहीं दिख रही", "antenatal"),
    ("बच्चे का बुखार नहीं है", "newborn"),
]


@pytest.mark.parametrize("text,vt", OCCURRENCE_CONTROLS)
def test_a_negated_occurrence_verb_still_hides_the_sign(text, vt):
    assert flags(text, vt) == {}


CHAIN_THROUGH_VERB_ROWS = [
    ("पैर सूज गया बुखार नहीं है", "antenatal", "ANC_SWELLING", "fever"),
    ("पैर सूज गए बुखार नहीं है", "antenatal", "ANC_SWELLING", "fever"),
    ("पाँव सूज गया बुखार नहीं है", "antenatal", "ANC_SWELLING", "fever"),
    ("हाथ सूज गए बुखार नहीं है", "antenatal", "ANC_SWELLING", "fever"),
    ("चेहरा सूज गया बुखार नहीं है", "antenatal", "ANC_SWELLING", "fever"),
    ("मुँह सूज गया बुखार नहीं है", "antenatal", "ANC_SWELLING", "fever"),
    ("पैर सूज गया खांसी नहीं है", "antenatal", "ANC_SWELLING", "cough"),
    ("पैर सूज गया उल्टी नहीं है", "antenatal", "ANC_SWELLING", "vomiting"),
]


@pytest.mark.parametrize("text,vt,code,denied", CHAIN_THROUGH_VERB_ROWS)
def test_a_negation_does_not_chain_through_a_verb_ending_term(text, vt, code, denied):
    assert flags(text, vt) == red(code)
    assert "swelling" not in negated_symptoms(text, vt)
    assert denied in negated_symptoms(text, vt)


def test_a_chain_between_plain_nouns_still_runs():  # control
    assert negated_symptoms("बुखार खांसी नहीं है", "antenatal") == {"fever", "cough"}


# --- finding 18: फिर and फिर भी do not carry a negator back to a finished sign ------------------

AFTER_FINISHED_ROWS = [
    ("बच्चे को झटके आए फिर नहीं उठा", "newborn", "NB_CONVULSION"),
    ("बच्चे को दौरा आया फिर नहीं उठा", "child", "CH_CONVULSION"),
    ("बेहोश हो गई फिर नहीं उठी", "antenatal", "ANC_FITS"),
    ("बुखार है फिर भी नहीं खा रही", "antenatal", "ANC_FEVER"),
    ("खून आया है फिर भी नहीं खा रही", "antenatal", "ANC_BLEEDING"),
    ("बच्चा सुस्त है फिर भी नहीं रो रहा", "newborn", "NB_LETHARGIC_LIMP"),
    ("बुखार है फिर नहीं खाया", "antenatal", "ANC_FEVER"),
    ("सूजन है फिर भी नहीं चल पा रही", "antenatal", "ANC_SWELLING"),
    ("बच्चे को फिट आया फिर भी नहीं उठा", "child", "CH_CONVULSION"),
    ("झटके आए फिर नहीं रोया", "newborn", "NB_CONVULSION"),
]


@pytest.mark.parametrize("text,vt,code", AFTER_FINISHED_ROWS)
def test_phir_after_a_finished_sign_starts_a_new_clause(text, vt, code):
    assert flags(text, vt) == red(code)


PHIR_CONTROLS = [  # "did not come again": the negator belongs to the sign
    ("बुखार फिर नहीं आया", "antenatal"),
    ("झटके फिर नहीं आए", "antenatal"),
    ("झटके फिर नहीं आए", "newborn"),
    ("बुखार फिर से नहीं आया", "antenatal"),
    ("बुखार दोबारा नहीं आया", "antenatal"),
]


@pytest.mark.parametrize("text,vt", PHIR_CONTROLS)
def test_phir_between_a_sign_noun_and_its_negator_still_negates(text, vt):
    assert flags(text, vt) == {}


# --- finding 19: adverbs and particles do not bridge after a finished predicate -----------------

ADVERB_AFTER_PREDICATE_ROWS = [
    ("खून आ रहा है ज़्यादा नहीं है", "antenatal", "ANC_BLEEDING"),
    ("बुखार है अब भी नहीं खा रही", "antenatal", "ANC_FEVER"),
    ("बुखार है तो भी नहीं आई", "antenatal", "ANC_FEVER"),
    ("बुखार है अभी तक नहीं खाया", "antenatal", "ANC_FEVER"),
    ("बुखार है बिल्कुल नहीं खा रही", "antenatal", "ANC_FEVER"),
    ("कभी बुखार है कभी नहीं है", "antenatal", "ANC_FEVER"),
    ("बच्चे को बुखार है ज़्यादा नहीं", "newborn", "NB_COLD_OR_FEVER"),
    ("पीलिया है ज़्यादा नहीं है", "newborn", "NB_JAUNDICE"),
    ("सूजन है ज़्यादा नहीं है", "antenatal", "ANC_SWELLING"),
]


@pytest.mark.parametrize("text,vt,code", ADVERB_AFTER_PREDICATE_ROWS)
def test_an_adverb_after_a_finished_predicate_does_not_bridge(text, vt, code):
    assert flags(text, vt)[code] == "red"


ADVERB_CONTROLS = [  # the adverb sits between the sign noun and its negator: still a negation
    ("बुखार बिल्कुल नहीं है", "antenatal"),
    ("बुखार अब नहीं है", "antenatal"),
    ("बुखार अभी नहीं है", "antenatal"),
    ("बुखार भी नहीं है", "antenatal"),
    ("बुखार तो नहीं है", "antenatal"),
    ("बुखार ज़्यादा नहीं है", "antenatal"),
    ("बुखार कभी नहीं आया", "antenatal"),
    ("बुखार अब भी नहीं है", "antenatal"),
    ("बुखार है ही नहीं", "antenatal"),
    ("बुखार आया ही नहीं", "antenatal"),
]


@pytest.mark.parametrize("text,vt", ADVERB_CONTROLS)
def test_an_adverb_next_to_the_sign_noun_still_negates(text, vt):
    assert flags(text, vt) == {}


def test_a_new_clause_after_a_negation_is_a_new_sign():
    assert flags("बुखार नहीं है फिर बुखार है", "antenatal") == red("ANC_FEVER")


# --- finding 20: बिना X के takes the next noun ---------------------------------------------------

BINA_ROWS = [
    ("खून आ रहा है बिना दर्द के", "antenatal", "ANC_BLEEDING"),
    ("पैर सूज गए हैं बिना दर्द के", "antenatal", "ANC_SWELLING"),
    ("बुखार है बिना खांसी के", "antenatal", "ANC_FEVER"),
    ("बच्चे को झटके आए बिना बुखार के", "newborn", "NB_CONVULSION"),
    ("बच्चे को दौरा आया बिना बुखार के", "child", "CH_CONVULSION"),
    ("बच्चे को फिट आया बिना बुखार के", "child", "CH_CONVULSION"),
    ("सूजन है बिना दर्द के", "antenatal", "ANC_SWELLING"),
    ("खून आ रहा है बिना बुखार के", "antenatal", "ANC_BLEEDING"),
    ("पानी निकल रहा है बिना दर्द के", "antenatal", "ANC_WATER_LEAKING"),
]


@pytest.mark.parametrize("text,vt,code", BINA_ROWS)
def test_bina_after_a_sign_does_not_negate_the_sign(text, vt, code):
    assert flags(text, vt)[code] == "red"


def test_bina_before_a_sign_keeps_its_yellow_check():  # control
    assert flags("बिना बुखार के", "antenatal") == {"ANC_FEVER": "check"}
    assert flags("बिना बुखार के खून आ रहा है", "antenatal")["ANC_BLEEDING"] == "red"
    assert flags("बुखार नहीं है बिना दवा के", "antenatal") == {}


# --- finding 21: a tag ना or न after a verb-ending sign phrase is not a negation -----------------

TAG_TAILS = ("ना", "न", "ना तो दवा दी", "न साहब", "ना और बुखार भी है")
_VERB_LAST_WORDS = {
    "आ", "आया", "आए", "आये", "आते", "बहा", "बहता", "बहती", "बहते", "बहने", "बहना", "गया", "रहा",
}  # fmt: skip


def _verb_ending_phrases():
    rows = []
    for sign in SIGNS.signs:
        for phrase in sign.hi:
            words = phrase.split()
            if len(words) > 1 and not phrase.endswith("*") and words[-1] in _VERB_LAST_WORDS:
                rows.append((phrase, sign.vt[0], sign.id))
    return rows


VERB_PHRASES = _verb_ending_phrases()


def test_the_scan_has_phrases_to_scan():
    assert len(VERB_PHRASES) >= 25


@pytest.mark.parametrize("tail", TAG_TAILS)
@pytest.mark.parametrize("phrase,vt,code", VERB_PHRASES)
def test_a_tag_after_any_verb_ending_sign_phrase_does_not_hide_it(phrase, vt, code, tail):
    assert code in flags(f"{phrase} {tail}", vt)


TAG_VERB_ROWS = [
    ("बच्चे को झटका आया ना", "newborn", "NB_CONVULSION"),
    ("बच्चे को फिट आया न", "newborn", "NB_CONVULSION"),
    ("दौरे आए ना", "newborn", "NB_CONVULSION"),
    ("बच्चे को झटका आया ना", "child", "CH_CONVULSION"),
    ("खून बहा ना", "antenatal", "ANC_BLEEDING"),
    ("पानी बहा ना", "antenatal", "ANC_WATER_LEAKING"),
    ("बुखार आया ना तो दवा दी", "antenatal", "ANC_FEVER"),
    ("बुखार आया न तो दवा दी", "antenatal", "ANC_FEVER"),
    ("सूजन आई ना तो दवा दी", "antenatal", "ANC_SWELLING"),
    ("बदन ठंडा ना", "newborn", "NB_COLD_OR_FEVER"),
    ("शरीर पीला ना", "newborn", "NB_JAUNDICE"),
    ("आँखें पीली ना", "newborn", "NB_JAUNDICE"),
]


@pytest.mark.parametrize("text,vt,code", TAG_VERB_ROWS)
def test_a_tag_particle_after_a_sign_phrase_keeps_it_red(text, vt, code):
    assert flags(text, vt)[code] == "red"


def test_a_mid_sentence_tag_does_not_hide_the_next_sign_either():
    assert flags("खून आया ना और बुखार भी है", "antenatal") == red("ANC_BLEEDING", "ANC_FEVER")


TAG_CONTROLS = [  # a ना or न straight after a sign noun, or in a wish, is still the word "no"
    ("बुखार ना हो", "antenatal"),
    ("बुखार नहीं है ना", "antenatal"),
    ("बुखार न", "antenatal"),
    ("बुखार ना", "antenatal"),
]


@pytest.mark.parametrize("text,vt", TAG_CONTROLS)
def test_na_after_a_sign_noun_is_still_a_negation(text, vt):
    assert flags(text, vt) == {}


# --- finding 22: a tag न after है is not a negation, whatever follows ---------------------------

TAG_NA_AFTER_COPULA_ROWS = [
    ("बुखार है न दवा दे दी", "antenatal", red("ANC_FEVER")),
    ("सूजन है न दवा दे दी", "antenatal", red("ANC_SWELLING")),
    ("बुखार है न साहब", "antenatal", red("ANC_FEVER")),
    ("बुखार है न डॉक्टर", "antenatal", red("ANC_FEVER")),
    ("बुखार है न भैया", "antenatal", red("ANC_FEVER")),
    ("बुखार है न आशा दीदी", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है न जाने कब से", "antenatal", red("ANC_BLEEDING")),
    ("बुखार है न और सूजन भी है", "antenatal", red("ANC_FEVER", "ANC_SWELLING")),
    ("पैर सूज गए हैं न और खून भी आ रहा है", "antenatal", red("ANC_SWELLING", "ANC_BLEEDING")),
    ("बुखार है ना दवा दे दी", "antenatal", red("ANC_FEVER")),
    ("बुखार है ना डॉक्टर", "antenatal", red("ANC_FEVER")),
    ("बच्चे को बुखार है न दवा दे दी", "newborn", red("NB_COLD_OR_FEVER")),
]


@pytest.mark.parametrize("text,vt,want", TAG_NA_AFTER_COPULA_ROWS)
def test_a_tag_na_after_a_present_copula_keeps_the_sign_raised(text, vt, want):
    assert flags(text, vt) == want


def test_a_न_that_opens_the_next_phrase_is_not_a_tag_here():  # control
    assert flags("बुखार है न खांसी", "antenatal") == red("ANC_FEVER")
    assert flags("बुखार नहीं है न", "antenatal") == {}


# --- finding 23: "neither ... nor" never raises red --------------------------------------------

NEITHER_NOR_ROWS = [
    ("ना तो बुखार है ना खून आ रहा है", "antenatal", {"ANC_FEVER"}),
    ("न तो बुखार है न ही खून आ रहा है", "antenatal", {"ANC_FEVER"}),
    ("न तो बुखार है न सूजन है", "antenatal", {"ANC_FEVER"}),
    ("ना बुखार है ना सूजन है", "antenatal", {"ANC_FEVER"}),
    ("न बुखार है न सूजन है", "antenatal", {"ANC_FEVER"}),
    ("ना तो सूजन है ना ही बुखार है", "antenatal", {"ANC_SWELLING"}),
    ("न तो खून आ रहा है न बुखार है", "antenatal", {"ANC_BLEEDING"}),
    ("ना तो बुखार है ना ही सूजन है", "antenatal", {"ANC_FEVER"}),
    ("न तो बच्चे को बुखार है न झटके आए", "newborn", {"NB_COLD_OR_FEVER"}),
]


@pytest.mark.parametrize("text,vt,gone", NEITHER_NOR_ROWS)
def test_neither_nor_never_raises_red(text, vt, gone):
    got = flags(text, vt)
    assert "red" not in got.values()
    assert not gone & got.keys()


def test_one_sided_na_still_leaves_the_other_sign_raised():  # control
    assert flags("बुखार नहीं है लेकिन सूजन है", "antenatal") == red("ANC_SWELLING")
    assert flags("ना तो बुखार है ना खांसी", "antenatal") == {}


# --- the scan reads the real sign table --------------------------------------------------------


def test_the_sign_table_file_is_the_one_the_scan_reads():
    path = Path(__file__).resolve().parents[2] / "app" / "domain" / "data" / "danger_signs.json"
    assert len(json.loads(path.read_text(encoding="utf-8"))["signs"]) == len(SIGNS.signs)
