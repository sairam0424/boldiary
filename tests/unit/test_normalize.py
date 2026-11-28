import pytest
from app.domain.normalize import WordConf, fold, normalize, tokenize


def test_n1_n2():
    assert normalize("ज़") == "ज़"  # precomposed nukta letter splits (NFC)
    assert (
        normalize("बीपी‍ १२०बटा८० ।") == "बीपी 120 बटा 80"
    )  # ZWJ deleted, digits ASCII, joins split, danda -> space
    assert normalize("BP 120/80") == "bp 120 / 80"  # '/' is its own token
    assert normalize("36.8डिग्री") == "36.8 डिग्री"  # '.' between digits survives
    assert normalize("फ़ॉलो-अप, कल.") == normalize("फ़ॉलो अप कल")


@pytest.mark.parametrize(
    "a,b",
    [
        ("हाँ", "हां"),
        ("हां", "हा"),
        ("नहीं", "नही"),
        ("तेज़", "तेज"),
        ("डेढ़", "डेढ"),
        ("पन्द्रह", "पंद्रह"),
        ("फ़ॉलो", "फालो"),
        ("फॉलो", "फालो"),
    ],
)
def test_fold_variants(a, b):
    assert fold(a) == fold(b)


def test_fold_keys():
    assert (fold("हाँ"), fold("नहीं"), fold("दिखता")) == ("हा", "नही", "दीखता") and fold(
        "दौरा"
    ) != fold("दौरान")


@pytest.mark.parametrize(
    "s", ["", "   ", "।।।", "‍‌", "बीपी 120/80", "तेज़ बुखार", "पाँच  लाख", "36.8°C", "abc DEF", "१२३४"]
)
def test_total_and_idempotent(s):
    assert normalize(normalize(s)) == normalize(s) and fold(fold(normalize(s))) == fold(
        normalize(s)
    )


def test_tokenize():
    clean = normalize("बीपी 120 बटा 80")
    toks = tokenize(clean)
    assert [t.text for t in toks] == ["बीपी", "120", "बटा", "80"] and all(
        clean[t.start : t.end] == t.text for t in toks
    )
    assert tokenize("हाँ", [WordConf("हाँ", 0.31)])[0].conf == 0.31 and tokenize("हाँ")[0].conf is None
    assert [t.conf for t in tokenize("बुखार है", [WordConf("बुखार", 0.4), WordConf("है", 0.9)])] == [
        0.4,
        0.9,
    ]
    assert tokenize("") == []
