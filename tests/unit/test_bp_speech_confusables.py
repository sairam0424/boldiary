"""R5: what the speech engine writes for the blood-pressure cue and for a number word.

Through the real voice path the engine turns the cue into a near-homophone (a letter-name run, a
transliteration of "ब्लड प्रेशर", an ordinary word that sounds like it) or writes a number word as
another word ("साठ" as "साथ"). The numbers beside such a cue were heard right and were dropped for
lack of a cue. The rules under test:

* a confusable cue counts only with structural evidence in the same short stretch: a plausible pair
  (systolic 70 to 260 over diastolic 40 to 150, at least ten apart);
* a number-word confusable is read only in the number position of a blood pressure, never outside;
* every reading that rests on a confusable is uncertain, and a high pair still raises the check;
* a reading that was already certain keeps its value and flag.

The confusable lists come from one synthetic voice and need a native check on real recordings.
"""

import pytest
from app.domain.extract import extract
from tests.support.clock import NOW

HIGH_CHECK = "ANC_HIGH_BP"


def run(text, visit="antenatal"):
    return extract(text, NOW, visit)


def read(text, visit="antenatal"):
    record = run(text, visit)
    value = record.bp.value
    return record, (None if value is None else (value.sys, value.dia))


def checks(record):
    return {flag.code for flag in record.danger_signs if flag.level == "check"}


# --- class A: the cue is misrecognised, the numbers are right --------------------------------------

CUE_VARIANTS = [
    ("वीटी", "एक सौ अठारह बटा छिहत्तर", (118, 76)),
    ("डीपी", "एक सौ छब्बीस बटा चौरासी", (126, 84)),
    ("पीपी", "एक सौ बाईस बटा अठहत्तर", (122, 78)),
    ("भीपी", "एक सौ चौंतीस बटा छियासी", (134, 86)),
    ("बीपीए", "एक सौ आठ बटा अड़सठ", (108, 68)),
    ("बीपीई", "एक सौ बारह बटा सत्तर", (112, 70)),
    ("वीपी", "एक सौ बयालीस बटा बानवे", (142, 92)),
    ("बीटी", "एक सौ छह बटा छियासठ", (106, 66)),
    ("बीड़ी", "एक सौ पैंतालीस बटा पंचानवे", (145, 95)),
    ("वी पी", "एक सौ तीस बटा नब्बे", (130, 90)),
    ("डी पी", "एक सौ चौबीस बटा अस्सी", (124, 80)),
    ("पी पी", "एक सौ दो बटा बासठ", (102, 62)),
    ("नीति", "एक सौ सोलह बटा चौहत्तर", (116, 74)),
    ("भीती", "एक सौ चौदह बटा बयासी", (114, 82)),
    ("ब्लड परेशर", "एक सौ दस बटा सत्तर", (110, 70)),
    ("ब्लंड प्रेशर", "एक सौ बीस बटा पचहत्तर", (120, 75)),
    ("ब्लडपरेशर", "एक सौ चौंतीस बटा बयासी", (134, 82)),
    ("ब्लेड प्रेसर", "एक सौ अट्ठाईस बटा अठहत्तर", (128, 78)),
    ("रक्त चाप", "एक सौ बत्तीस बटा छियासी", (132, 86)),
    ("बीप", "एक सौ चौवन बटा नब्बे", (154, 90)),
]


@pytest.mark.parametrize(("cue", "spoken", "pair"), CUE_VARIANTS)
def test_a_misrecognised_cue_with_a_plausible_pair_reads_it_as_uncertain(cue, spoken, pair):
    record, got = read(f"{cue} {spoken} है")
    assert got == pair
    assert record.bp.uncertain is True
    assert record.bp.source_quote is not None
    assert record.bp.source_quote in record.transcript


@pytest.mark.parametrize(
    ("cue", "spoken"),
    [
        ("बीती", "एक सौ साठ बटा एक सौ दस"),
        ("नीति", "एक सौ सत्तर बटा एक सौ बीस"),
        ("बीपीओ", "एक सौ पचास बटा एक सौ"),
        ("ब्लड परेशर", "एक सौ चालीस बटा एक सौ"),
    ],
)
def test_a_high_pair_after_a_misrecognised_cue_still_raises_the_check(cue, spoken):
    record, got = read(f"{cue} {spoken}")
    assert got is not None
    assert record.bp.uncertain is True
    assert HIGH_CHECK in checks(record)


# --- structural evidence -------------------------------------------------------------------------

EVIDENCE_FRAMES = [
    ("डीपी एक सौ छब्बीस बता चौरासी", (126, 84)),  # a misheard connector
    ("बीती एक सौ बाईस अठहत्तर", (122, 78)),  # two numbers, no connector
    ("डीपी ऊपर का एक सौ बारह नीचे का सत्तर", (112, 70)),  # the ऊपर का frame
    ("वीपी 126/84", (126, 84)),  # digits and a slash
    ("नीति 118 76", (118, 76)),  # digits, no connector
    ("बीती १३० बटा ९०", (130, 90)),  # Devanagari digits
    ("एक सौ बीस बटा अस्सी बीटी है", (120, 80)),  # the pair said before the cue
    ("पीपी जी एक सौ दस बटा सत्तर", (110, 70)),  # a filler after the cue
    ("डीबी आज एक सौ तीस बटा नब्बे", (130, 90)),  # a word between the cue and the pair
    ("बीपीओ ऊपर का एक सौ आठ नीचे का अड़सठ", (108, 68)),  # a trailing sound on the cue
]


@pytest.mark.parametrize(("text", "pair"), EVIDENCE_FRAMES)
def test_the_pair_may_come_in_any_of_the_blood_pressure_frames(text, pair):
    record, got = read(text)
    assert got == pair
    assert record.bp.uncertain is True


# --- class A negatives: a confusable word with no plausible pair is just a word ---------------------

NO_PAIR = [
    "बीती रात बुखार था",
    "नीति आयोग की बैठक में गई थी",
    "बीबी के साथ आई है",
    "बीबी साठ साल की है",
    "बीती एक तारीख को बीमार थी",
    "बीबी चालीस बटा एक सौ दस",  # the diastolic is the larger number
    "बीबी साठ बटा पचास",  # the systolic is below 70
    "बीबी अस्सी बटा पचहत्तर",  # less than ten apart
    "नीति एक सौ बीस बटा अस्सी दिन बाद आना",  # the second number counts days
    "बीबी नहीं एक सौ बीस बटा अस्सी",  # a "no" stands between
    "बीबी की जाँच आज सुबह घर पर हुई एक सौ बीस बटा अस्सी",  # the pair is far from the word
    "नीति वजन साठ किलो",  # a weight, no pair
    "पीपी ने दो सौ रुपये दिए",  # money
    "बीती रात दो बजे आई थी",  # a clock time
    "बीबी का फोन आया था",
]


@pytest.mark.parametrize("text", NO_PAIR)
def test_a_confusable_word_without_a_plausible_pair_reads_nothing(text):
    record, got = read(text)
    assert got is None
    assert HIGH_CHECK not in checks(record)


# --- बीबी (wife) is an ordinary word: no cue for a normal pair, only the cue-less rule for a high one --

WIFE_SPELLINGS = ["बीबी", "बी बी", "बिबी"]


@pytest.mark.parametrize("wife", WIFE_SPELLINGS)
@pytest.mark.parametrize(
    "frame",
    [
        "{w} एक सौ बारह बटा सत्तर",  # connector
        "{w} 118/76",  # digits and a slash
        "{w} एक सौ बीस बता अस्सी",  # a misheard connector
        "{w} ऊपर का एक सौ दस नीचे का सत्तर",  # the ऊपर का frame
        "{w} एक सौ बाईस अठहत्तर",  # two numbers in a row
        "एक सौ बीस बटा अस्सी {w} है",  # the pair said before the word
        "{w} एक सौ दस बटा साथ",  # saath is no sixty: the word is no cue
    ],
)
def test_the_wife_word_is_no_cue_for_a_normal_pair(wife, frame):
    record, got = read(frame.format(w=wife))
    assert got is None
    assert HIGH_CHECK not in checks(record)


@pytest.mark.parametrize("wife", WIFE_SPELLINGS)
@pytest.mark.parametrize(
    ("frame", "pair"),
    [
        ("{w} एक सौ साठ बटा एक सौ दस", (160, 110)),
        ("{w} 160/110", (160, 110)),
        ("{w} एक सौ चालीस बाई नब्बे", (140, 90)),
        ("{w} आज एक सौ तीस बटा नब्बे", (130, 90)),
    ],
)
def test_a_high_pair_after_the_wife_word_is_left_to_the_cueless_rule(wife, frame, pair):
    record, got = read(frame.format(w=wife))
    assert got == pair
    assert record.bp.uncertain is True
    assert HIGH_CHECK in checks(record)


# --- ordinary words that double as look-alike cues -------------------------------------------------

ORDINARY_WORD_WITH_A_NORMAL_PAIR = [
    "बीबी एक सौ बारह बटा सत्तर",  # wife, right beside the pair
    "बीती रात दर्द हुआ फिर एक सौ दस बटा सत्तर",  # past: the pair is too far to be evidence
    "नीति आयोग की बैठक में जाने के बाद एक सौ बीस बटा अस्सी",  # policy: the same
    "बीप की आवाज़ के बाद नर्स चली गई एक सौ बीस बटा अस्सी",  # beep: the same
]


@pytest.mark.parametrize("text", ORDINARY_WORD_WITH_A_NORMAL_PAIR)
def test_an_ordinary_word_beside_a_normal_pair_reads_nothing(text):
    record, got = read(text)
    assert got is None
    assert HIGH_CHECK not in checks(record)


ORDINARY_WORD_WITH_A_HIGH_PAIR = [
    ("बीती एक सौ साठ बटा एक सौ दस", (160, 110)),
    ("नीति एक सौ चालीस बटा नब्बे", (140, 90)),
    ("बीप एक सौ पचास बटा एक सौ", (150, 100)),
    ("बीती ऊपर का एक सौ साठ नीचे का एक सौ दस", (160, 110)),
]


@pytest.mark.parametrize(("text", "pair"), ORDINARY_WORD_WITH_A_HIGH_PAIR)
def test_an_ordinary_word_beside_a_high_pair_is_an_uncertain_reading_with_the_check(text, pair):
    record, got = read(text)
    assert got == pair
    assert record.bp.uncertain is True
    assert HIGH_CHECK in checks(record)


# --- no regressions: a certain reading stays certain -------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "बीपी एक सौ बीस बटा अस्सी",
        "बीबी बीपी एक सौ बीस बटा अस्सी",
        "बीपी बीबी एक सौ बीस बटा अस्सी",
        "बीपी एक सौ बीस बटा अस्सी बीबी के साथ आई",
        "बीती रात का बीपी एक सौ बीस बटा अस्सी था",
        "बीपी एक सौ बीस बटा अस्सी साथ में आयरन की गोली",
    ],
)
def test_a_pair_that_already_reads_certain_keeps_its_value_and_flag(text):
    record, got = read(text)
    assert got == (120, 80)
    assert record.bp.uncertain is False


def test_a_certain_high_pair_keeps_its_check_beside_a_confusable_word():
    record, got = read("बीबी की बीपी एक सौ साठ बटा एक सौ दस है")
    assert got == (160, 110)
    assert record.bp.uncertain is False
    assert HIGH_CHECK in checks(record)


# --- class B: a number word heard as another word, inside a blood pressure only --------------------

NUMBER_WORD_VARIANTS = [
    ("बीपी एक सौ बीस बटा साथ", (120, 60)),
    ("बीपी एक सौ बीस बटा साथ है", (120, 60)),
    ("बीपी एक सौ पंद्रह बता साथ", (115, 60)),
    ("बीपी ऊपर का एक सौ दस नीचे का साथ", (110, 60)),
    ("ब्लड प्रेशर एक सौ दो बाई साथ", (102, 60)),
    ("बीपी एक सौ तीस बाई साथ", (130, 60)),
    ("बीपी 110/साथ", (110, 60)),
    ("बीपी 100 बटा साथ", (100, 60)),
    ("बीपी एक सौ साथ बटा नब्बे", (160, 90)),
    ("बीपी अस्सी साथ है", (80, 60)),
    ("बीपी एक सा बीस बटा अस्सी", (120, 80)),
    ("बीपी एक सा चालीस बटा सौ", (140, 100)),
    ("डीपी एक सौ दस बटा साथ", (110, 60)),
]


@pytest.mark.parametrize(("text", "pair"), NUMBER_WORD_VARIANTS)
def test_a_number_word_heard_as_another_word_is_read_in_a_blood_pressure(text, pair):
    record, got = read(text)
    assert got == pair
    assert record.bp.uncertain is True


def test_a_lone_systolic_heard_through_a_confusable_still_raises_the_check():
    record, got = read("बीपी एक सौ साथ")
    assert got is None
    assert HIGH_CHECK in checks(record)


@pytest.mark.parametrize(
    "text",
    [
        "बीपी एक सौ बीस बटा तीस",
        "बीपी एक सौ बीस बटा अठासी",
        "बीपी एक सौ बयालीस बटा चौंतालीस",
    ],
)
def test_a_spelling_variant_of_a_number_word_is_not_a_confusable_and_stays_certain(text):
    record, got = read(text)
    assert got is not None
    assert record.bp.uncertain is False


# --- class B negatives: साथ is never a number outside a blood pressure ------------------------------


def test_saath_is_not_a_weight_outside_a_blood_pressure():
    record = run("वजन साथ किलो")
    assert record.weight_kg.value is None
    assert record.bp.value is None


def test_saath_is_not_a_baby_age():
    record = run("बच्चा साथ दिन का है", "newborn")
    assert record.baby_age_days.value is None


def test_saath_is_not_an_hb_value():
    record = run("हीमोग्लोबिन साथ")
    assert record.hb_g_dl.value is None


@pytest.mark.parametrize(
    "text",
    [
        "बच्चा माँ के साथ है",
        "साथ में आयरन की गोली",
        "बीपी नहीं लिया बच्चा माँ के साथ गया",
        "बीपी लिया साथ में वजन साठ किलो",
        "बीपी एक सौ बीस साथ में दवा",
        "बीपी एक सौ बीस के साथ",
        "बीपी एक सौ बीस बटा अस्सी बच्चे के साथ",
        "बीपी बच्चे के साथ आए थे एक सौ बीस",
        "बीपी एक सा रहता है",
        "थोड़ा सा बीपी कम है",
        "बीपी एक सा बच्चे का",
        "बीपी नब्बे साथ में चला",
    ],
)
def test_saath_and_sa_beside_a_blood_pressure_cue_are_not_rewritten_outside_a_pair(text):
    record, got = read(text)
    assert got in (None, (120, 80))
    if got is not None:
        assert record.bp.uncertain is False
    assert HIGH_CHECK not in checks(record)


def test_a_weight_said_as_saath_beside_a_certain_blood_pressure_is_left_alone():
    record = run("बीपी एक सौ बीस बटा अस्सी वजन साथ किलो")
    assert record.weight_kg.value is None
    assert (record.bp.value.sys, record.bp.value.dia) == (120, 80)
    assert record.bp.uncertain is False


def test_the_weight_sixty_after_a_blood_pressure_is_not_taken_into_it():
    record = run("बीपी नहीं लिया वजन साठ किलो")
    assert record.bp.value is None
    assert record.weight_kg.value == 60.0
