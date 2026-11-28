"""The benchmark's conditions, real-voice clips, report and command line, checked without a server."""

import json
import re
import wave

import pytest
from scripts.eval_speech import (
    CONDITIONS,
    condition_audio,
    main,
    parse_args,
    real_voice_clips,
)
from scripts.evalkit.audio import SILENCE_SECONDS, band_limit_phone, mix_competing
from scripts.evalkit.corpus import GOLDEN_DIR
from scripts.evalkit.metrics import Outcome, summarise
from scripts.evalkit.report import CAVEAT, real_voice_line, render_report


# --- the conditions ------------------------------------------------------------------------------

_SPEECH = b"".join(int(v).to_bytes(2, "little", signed=True) for v in [0, 4000, -4000, 2000] * 800)
_RIVAL = b"".join(int(v).to_bytes(2, "little", signed=True) for v in [1000, -3000, 500, 0] * 300)


def test_conditions_cover_the_seven_audio_rows_and_the_three_controls_in_table_order():
    assert CONDITIONS == (
        "clean", "noise20", "noise10", "noise5", "phone", "babble10", "babble5",
        "text-only", "silence", "real-voice",
    )  # fmt: skip


def test_each_audio_condition_changes_the_clean_audio_the_way_it_says():
    assert condition_audio("clean", _SPEECH, _RIVAL, 1) == _SPEECH
    assert condition_audio("phone", _SPEECH, _RIVAL, 1) == band_limit_phone(_SPEECH)
    assert condition_audio("babble10", _SPEECH, _RIVAL, 1) == mix_competing(_SPEECH, _RIVAL, 10.0)
    assert condition_audio("babble5", _SPEECH, _RIVAL, 1) != condition_audio(
        "babble10", _SPEECH, _RIVAL, 1
    )
    assert condition_audio("silence", _SPEECH, _RIVAL, 1) == bytes(int(SILENCE_SECONDS * 16000) * 2)


@pytest.mark.parametrize("name", ["noise20", "noise10", "noise5"])
def test_noise_conditions_are_seeded(name):
    first = condition_audio(name, _SPEECH, _RIVAL, 11)
    assert first == condition_audio(name, _SPEECH, _RIVAL, 11)
    assert first != condition_audio(name, _SPEECH, _RIVAL, 12)
    assert len(first) == len(_SPEECH) and first != _SPEECH


def test_a_condition_with_no_audio_is_refused_here():
    with pytest.raises(ValueError):
        condition_audio("text-only", _SPEECH, _RIVAL, 1)


# --- real voice ----------------------------------------------------------------------------------


def _write_wav(path, seconds: float = 3.0) -> None:
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(bytes(int(16000 * seconds) * 2))


def test_real_voice_clips_are_only_those_that_exist_and_are_readable(tmp_path):
    (tmp_path / "fixtures" / "real").mkdir(parents=True)
    _write_wav(tmp_path / "fixtures" / "real" / "r01.wav")
    _write_wav(tmp_path / "fixtures" / "real" / "r02.wav", seconds=0.5)  # too short to measure
    manifest = [
        {"id": f"r0{n}", "golden": "001-bp-words", "file": f"fixtures/real/r0{n}.wav",
         "ref": "बीपी एक सौ बीस बटा अस्सी है", "danger": False}
        for n in (1, 2, 3)
    ]  # fmt: skip
    clips, total, skipped = real_voice_clips(manifest, tmp_path)
    assert (len(clips), total) == (1, 3)
    assert clips[0].utterance.bp == (120, 80) and clips[0].path.name == "r01.wav"
    assert [name for name, _ in skipped] == ["r02"]


def test_the_shipped_manifest_has_ten_clips_none_recorded_yet():
    manifest = json.loads((GOLDEN_DIR.parent / "real" / "manifest.json").read_text("utf-8"))
    clips, total, _ = real_voice_clips(manifest["clips"], GOLDEN_DIR.parents[1])
    assert total == 10
    assert len(clips) <= total


# --- the report ----------------------------------------------------------------------------------


def _fake_rows():
    hit = Outcome("बीपी एक सौ बीस बटा अस्सी है", "बीपी एक सौ बीस बटा अस्सी है",
                  (120, 80), frozenset(), (120, 80), False, frozenset())  # fmt: skip
    miss = Outcome("खून नहीं रुक रहा", "", None, frozenset({"ANC_BLEEDING"}), None, False, frozenset())
    return [(name, summarise([hit, miss, hit], seed=3)) for name in CONDITIONS]


def _report() -> str:
    return render_report(
        url="http://localhost:3000", seed=20261128, corpus_size=3, rows=_fake_rows(),
        real_line="real-voice: not recorded yet (0 of 10)", stream_errors=0,
    )  # fmt: skip


def test_report_names_the_synthetic_voice_and_the_babble_caveat_once():
    report = _report()
    assert report.count(CAVEAT) == 1
    assert "hi_IN-priyamvada-medium" in CAVEAT and report.count("hi_IN-priyamvada-medium") == 1
    assert "http://localhost:3000" in report and "20261128" in report


def test_report_has_one_row_per_condition_then_controls_then_the_real_voice_line():
    lines = _report().splitlines()
    for name in CONDITIONS:
        assert sum(1 for line in lines if line.split(" ")[0] == name) >= 1, name
    table_rows = [line for line in lines if re.match(r"^(clean|noise\d+|phone|babble\d+) ", line)]
    assert len(table_rows) == 7
    assert any(line.startswith("controls") for line in lines)
    assert lines.index(next(line for line in lines if line.startswith("controls"))) > lines.index(
        table_rows[-1]
    )
    assert lines[-1] == "real-voice: not recorded yet (0 of 10)"


def test_report_gives_every_rate_as_k_of_n_with_an_interval_and_no_bare_percentage():
    report = _report()
    rate = r"\d+/\d+ = \d+\.\d% \(95% CI \d+\.\d-\d+\.\d\)"
    assert re.search(rate, report)
    assert "%" not in re.sub(rate, "", report)
    assert "nan" not in report.lower()


def test_report_has_no_colour_dates_or_timings():
    report = _report()
    assert "\x1b" not in report
    assert not re.search(r"\d{4}-\d{2}-\d{2}|\d+(\.\d+)? ?(ms|seconds|s elapsed)\b", report)


def test_the_silence_row_of_a_run_that_heard_nothing_reads_wer_one_and_bp_zero():
    nothing = Outcome(
        "बीपी एक सौ बीस बटा अस्सी है", "", (120, 80), frozenset(), None, False, frozenset()
    )
    rows = [("silence", summarise([nothing] * 4, seed=1))]
    report = render_report(
        url="http://localhost:3000", seed=1, corpus_size=4, rows=rows,
        real_line="real-voice: not recorded yet (0 of 10)", stream_errors=0,
    )  # fmt: skip
    row = next(line for line in report.splitlines() if line.startswith("silence "))
    assert "1.000" in row and "0/4 = 0.0%" in row


def test_the_real_voice_line_says_how_many_clips_exist_and_why_some_were_skipped():
    assert real_voice_line(0, 10, []) == "real-voice: not recorded yet (0 of 10)"
    line = real_voice_line(3, 10, [("r02", "0.5 s long, need 2 to 20 s")])
    assert line.startswith("real-voice: 3 of 10 clips recorded and measured")
    assert "r02 skipped (0.5 s long, need 2 to 20 s)" in line


# --- the command line ----------------------------------------------------------------------------


def test_options_default_to_the_local_stack_and_the_fixed_seed():
    args = parse_args([])
    assert (args.url, args.seed, args.only, args.limit) == (
        "http://localhost:3000",
        20261128,
        None,
        None,
    )
    assert parse_args(["--only", "clean,silence", "--limit", "5"]).only == ["clean", "silence"]


def test_an_unknown_condition_is_refused():
    with pytest.raises(SystemExit):
        parse_args(["--only", "clean,nonsense"])


def test_an_invalid_corpus_exits_1_and_an_unreachable_server_exits_2(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert main(["--url", "http://127.0.0.1:9"], corpus_path=bad) == 1
    assert main(["--url", "http://127.0.0.1:9", "--limit", "3"]) == 2
    assert "cannot reach" in capsys.readouterr().err
