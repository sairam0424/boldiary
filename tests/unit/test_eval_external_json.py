"""`scripts/eval_external.py run --json PATH`: additive, and the default stdout stays identical.

The same fake dataset as ``test_eval_external_run.py``; the stream runner and the readiness probe
are injected, so no socket is opened and no stack is needed.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from scripts import eval_external
from scripts.eval_external import DEFAULT_SEED, DEFAULT_URL, main
from scripts.evalkit import results
from scripts.evalkit.external import load_manifest, parse_tsv
from scripts.evalkit.external_score import CUT, SCORED, ClipRun, build_rows, format_report
from tests.support.fleurs_world import SAID, World


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def heard(text: str, reason: str = "silence") -> dict[str, Any]:
    return {
        "ready": {"max_turn_s": 60},
        "turn_end": {"text": text, "reason": reason},
        "error": None,
    }


def mixed_plan() -> dict[str, Any]:
    """a.wav is read right, b.wav comes back empty, c.wav is cut at the turn limit."""
    return {
        "a.wav": heard(SAID["a.wav"]),
        "b.wav": heard("", "no_speech"),
        "c.wav": heard("बीपी", "max_turn"),
    }


def run_main(world: World, plan: dict[str, Any], *extra: str) -> int:
    return main(
        ["run", *world.args(), *extra],
        runner=lambda url, path, **_: plan[Path(path).name],
        ready=lambda base: (True, "ok"),
        sleep=lambda seconds: None,
    )


def fetched(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    assert world.fetch() == 0
    capsys.readouterr()


def by_id(doc: dict[str, Any]) -> dict[str, Any]:
    return {metric["id"]: metric for metric in doc["metrics"]}


# --- the printout does not change ----------------------------------------------------------------


def test_the_default_stdout_is_exactly_the_report_and_the_flag_does_not_change_it(
    world, tmp_path, capsys
):
    fetched(world, capsys)
    assert run_main(world, mixed_plan()) == 0
    plain = capsys.readouterr().out

    manifest = load_manifest(world.manifest)
    refs = parse_tsv((world.cache / "test.tsv").read_text(encoding="utf-8"), manifest.clip_ids)
    runs = [
        ClipRun("a.wav", 0.5, SCORED, SAID["a.wav"], "silence"),
        ClipRun("b.wav", 1.0, SCORED, "", "no_speech"),
        ClipRun("c.wav", 1.5, CUT, "बीपी", "max_turn"),
    ]
    report = format_report(manifest, DEFAULT_URL, 60.0, runs, build_rows(refs, runs, DEFAULT_SEED))
    assert plain == report + "\n"

    target = tmp_path / "out" / "external.json"
    assert run_main(world, mixed_plan(), "--json", str(target)) == 0
    flagged = capsys.readouterr()
    assert flagged.out == plain
    assert str(target) not in flagged.out and str(target) not in flagged.err


def test_without_the_flag_nothing_is_written_beside_the_cache(world, tmp_path, capsys):
    fetched(world, capsys)
    before = sorted(path.name for path in tmp_path.rglob("*.json"))
    assert run_main(world, mixed_plan()) == 0
    assert sorted(path.name for path in tmp_path.rglob("*.json")) == before


# --- the document --------------------------------------------------------------------------------


def test_the_flag_writes_one_valid_document_with_the_numbers_of_the_run(world, tmp_path, capsys):
    fetched(world, capsys)
    target = tmp_path / "run.json"
    assert run_main(world, mixed_plan(), "--json", str(target)) == 0
    doc = results.read_json(target)
    assert (doc["schema"], doc["suite"], doc["set"]) == (1, "external", "fleurs-hi_in-test")
    assert doc["git_sha"] == "" or len(doc["git_sha"]) == 40
    assert doc["created"] == "" and doc["failures"] == []
    assert doc["dataset"] == "x/y" and doc["seed"] == DEFAULT_SEED
    metrics = by_id(doc)
    # a.wav is exact (0 of 7 words, 0 of 27 characters); b.wav is empty (4 of 4, 15 of 15)
    assert (metrics["external.wer"]["value"], metrics["external.wer"]["n"]) == (4 / 11, 11)
    assert (metrics["external.cer"]["value"], metrics["external.cer"]["n"]) == (15 / 42, 42)
    assert (metrics["external.wer_no_digit"]["value"], metrics["external.wer_no_digit"]["n"]) == (
        0.0,
        7,
    )
    counts = {key: (metric["k"], metric["n"]) for key, metric in metrics.items() if "k" in metric}
    assert counts == {
        "external.clips_scored": (2, 3),
        "external.clips_cut": (1, 3),
        "external.clips_failed": (0, 3),
        "external.clips_empty": (1, 2),
    }


def test_the_document_never_holds_a_clip_id_a_reference_or_a_transcript(world, tmp_path, capsys):
    fetched(world, capsys)
    target = tmp_path / "run.json"
    assert run_main(world, mixed_plan(), "--json", str(target)) == 0
    text = target.read_text(encoding="utf-8")
    for secret in (*SAID, *SAID.values(), "बीपी"):
        assert secret not in text


def test_refused_clips_are_counted_and_no_error_rate_is_invented(world, tmp_path, capsys):
    fetched(world, capsys)
    busy = {"turn_end": None, "error": {"code": "busy"}}
    target = tmp_path / "run.json"
    assert run_main(world, {clip: busy for clip in SAID}, "--json", str(target)) == 0
    metrics = by_id(results.read_json(target))
    assert set(metrics) == {"external.clips_scored", "external.clips_cut", "external.clips_failed"}
    assert metrics["external.clips_scored"]["k"] == 0
    assert (metrics["external.clips_failed"]["k"], metrics["external.clips_failed"]["n"]) == (3, 3)


def test_the_flag_follows_limit_and_sample(world, tmp_path, capsys):
    fetched(world, capsys)
    target = tmp_path / "run.json"
    assert run_main(world, mixed_plan(), "--limit", "2", "--json", str(target)) == 0
    metrics = by_id(results.read_json(target))
    assert metrics["external.clips_scored"]["n"] == 2
    assert metrics["external.clips_scored"]["k"] == 2


def test_the_document_is_written_after_the_report_in_stable_text(world, tmp_path, capsys):
    fetched(world, capsys)
    target = tmp_path / "run.json"
    assert run_main(world, mixed_plan(), "--json", str(target)) == 0
    text = target.read_text(encoding="utf-8")
    assert text == results.dumps(json.loads(text))


# --- when the document cannot be written ---------------------------------------------------------


def test_an_unwritable_path_exits_2_after_the_report_was_printed(world, tmp_path, capsys):
    fetched(world, capsys)
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    target = blocker / "run.json"
    assert run_main(world, mixed_plan(), "--json", str(target)) == 2
    captured = capsys.readouterr()
    assert "clips: 3 selected; 2 scored" in captured.out
    assert f"cannot write {target}" in captured.err
    assert blocker.read_text(encoding="utf-8") == "a file, not a folder"


# --- the command line ----------------------------------------------------------------------------


def test_the_flag_belongs_to_run_and_not_to_fetch(world, tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        main(["fetch", *world.args(), "--json", str(tmp_path / "x.json")], opener=world.opener)
    assert stop.value.code == 2
    assert "unrecognized arguments: --json" in capsys.readouterr().err
    args = eval_external.parse_args(["run", *world.args()])
    assert args.json is None
