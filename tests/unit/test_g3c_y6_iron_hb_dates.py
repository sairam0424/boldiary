"""G3c lane Y6: two edge cases of fixes that were too narrow, each written as the rule of its class.

* 7: inside the clause of the iron tablets a negator that follows the verb group negates it, with any
  particle ("ही", "भी", "कभी", "तो"), copula, auxiliary or compound-verb part in between. A negator
  of a later clause or of another sign phrase ("दीं बुखार नहीं है") does not.
* 9: a number followed by a month name, or by "को" after a test word, is a date or a schedule and
  never a haemoglobin; the control readings stay readings.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract, verify_quotes
from tests.support.clock import NOW

ROSTER = load_roster()


def ex(text, vt="antenatal"):
    return extract(text, NOW, vt)


# --- 7: a negator past particles and compound-verb parts means not given ----------------------------

NOT_GIVEN_VERB_GROUPS = [
    "{iron} खाई ही नहीं",
    "{iron} खाई भी नहीं",
    "{iron} ली ही नहीं",
    "{iron} लेती ही नहीं",
    "{iron} दे दी नहीं",
    "{iron} खा ली नहीं",
    "{iron} दी न गई",
    "{iron} खाई कभी नहीं",
    "{iron} दी तो नहीं",
    "{iron} खाई तो नहीं है",
    "{iron} दी ही नहीं गई",
    "{iron} खा रही ही नहीं",
    "{iron} ले ली भी नहीं",
    "{iron} खाई बिल्कुल नहीं",
    "{iron} दी जा नहीं",
]
IRONS = ["आयरन की गोली", "आयरन की गोलियाँ", "आईएफए"]


@pytest.mark.parametrize("iron", IRONS)
@pytest.mark.parametrize("template", NOT_GIVEN_VERB_GROUPS)
def test_a_negator_after_the_verb_group_means_not_given(iron, template):
    text = template.format(iron=iron)
    record = ex(text)
    assert record.ifa_given.value is False, text
    assert verify_quotes(record) == []


@pytest.mark.parametrize(
    "text",
    [
        "आयरन की गोलियाँ दीं, बुखार नहीं है",
        "आयरन की गोली दी बीपी नहीं लिया",
        "आयरन की गोलियाँ दीं खून नहीं आया",
        "आयरन की गोली खाई सिर दर्द नहीं है",
        "आईएफए दी चक्कर नहीं",
        "आयरन की गोली खाई ही बुखार नहीं है",
        "आयरन की गोली दे दी पानी नहीं निकल रहा",
        "आयरन की गोली खाई भी सूजन नहीं है",
        "आयरन की गोली दी गई बुखार नहीं है",
        "आयरन की गोली खाई ना",
        "आयरन की गोली खाई, ही",
        "आयरन की गोली दी न",
    ],
)
def test_an_unrelated_later_negator_or_no_negator_keeps_given_iron(text):
    assert ex(text).ifa_given.value is True, text


@pytest.mark.parametrize(
    "text",
    [
        "आयरन की गोली नहीं ली",
        "आयरन की गोलियाँ नहीं दीं",
        "आयरन की गोली ना दी",
        "आईएफए नहीं दी",
        "आयरन की गोली दी नहीं",
        "आयरन की गोली खाई नहीं है",
        "आयरन की गोली खा नहीं रही",
        "आयरन की गोली ही नहीं खाई",
    ],
)
def test_the_earlier_not_given_forms_stay_not_given(text):
    assert ex(text).ifa_given.value is False, text


@pytest.mark.parametrize("repl", ["नहीं आयरन की गोली खाई ही नहीं", "नहीं आयरन की गोली दे दी नहीं"])
def test_the_reply_with_a_particle_keeps_not_given_false(repl):
    old = ex("आयरन की गोलियाँ नहीं दीं")
    assert old.ifa_given.value is False
    command = interpret_reply(repl, old, allow_confirm=True, roster=ROSTER)
    assert apply_command(old, command).ifa_given.value is False


def test_the_reply_with_a_particle_turns_given_to_not_given():
    old = ex("आयरन की गोलियाँ दीं")
    assert old.ifa_given.value is True
    command = interpret_reply("नहीं आयरन की गोली खाई ही नहीं", old, allow_confirm=True, roster=ROSTER)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"ifa_given": False}
    assert apply_command(old, command).ifa_given.value is False


# --- 9: a month-name date or a "को" day after a haemoglobin cue is not a reading ---------------------

CUES = ["हीमोग्लोबिन", "एचबी", "हिमोग्लोबिन", "Hb"]
MONTHS = [
    "जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर",
    "नवंबर", "दिसंबर", "सितम्बर", "दिसम्बर",
]  # fmt: skip


@pytest.mark.parametrize("cue", CUES)
@pytest.mark.parametrize("month", MONTHS)
@pytest.mark.parametrize("tail", ["को", "को होगी", ""])
def test_a_month_name_after_the_number_is_a_date_not_a_haemoglobin(cue, month, tail):
    text = f"{cue} की जाँच 10 {month} {tail}".strip()
    assert ex(text).hb_g_dl.value is None, text
    text = f"{cue} जाँच 5 {month} {tail}".strip()
    assert ex(text).hb_g_dl.value is None, text


@pytest.mark.parametrize("cue", CUES)
@pytest.mark.parametrize(
    "tail",
    ["8 को", "10 को होगी", "7 को हो जाएगी", "12 को है"],
)
@pytest.mark.parametrize("test_word", ["जाँच", "टेस्ट"])
def test_a_day_with_ko_after_a_test_word_is_a_schedule_not_a_haemoglobin(cue, tail, test_word):
    assert ex(f"{cue} की {test_word} {tail}").hb_g_dl.value is None


@pytest.mark.parametrize(
    "text,value",
    [
        ("हीमोग्लोबिन सात", 7.0),
        ("हीमोग्लोबिन 10 है", 10.0),
        ("हीमोग्लोबिन 9.5", 9.5),
        ("एचबी 11 है", 11.0),
        ("हीमोग्लोबिन की जाँच 8 है", 8.0),
        ("हीमोग्लोबिन 6 ग्राम", 6.0),
    ],
)
def test_the_real_readings_stay_readings(text, value):
    record = ex(text)
    assert record.hb_g_dl.value == value
    assert record.hb_g_dl.uncertain is False


def test_a_tarikh_date_stays_empty():
    assert ex("हीमोग्लोबिन की जाँच 5 तारीख को").hb_g_dl.value is None


def test_a_reading_directly_before_ko_is_kept_but_marked_uncertain():
    record = ex("हीमोग्लोबिन 6 को")
    assert record.hb_g_dl.value == 6.0
    assert record.hb_g_dl.uncertain is True


def test_a_month_date_does_not_hide_a_real_reading_said_before_it():
    record = ex("हीमोग्लोबिन 9 है अगली जाँच 10 दिसंबर को")
    assert record.hb_g_dl.value == 9.0
