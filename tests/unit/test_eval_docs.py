"""scripts/eval_docs.py and the page it renders: fixture data first, then the committed files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from scripts import eval_docs
from scripts.eval_docs import SnapshotError
from scripts.evalkit import docs_page, results
from scripts.evalkit.results import failure, merged_document, rate_metric, run_document
from scripts.evalkit.results import value_metric
from scripts.evalkit.stats import wilson

ROOT = Path(__file__).resolve().parents[2]
SHA = "abcdefabcdefabcdefabcdefabcdefabcdefabcd"
SECRETS = ("case-secret-id", "SENTENCE-SENTINEL")  # ids and sentences must never reach a snapshot
STATIC_NUMBERS = {"95", "2025", "2026"}  # the confidence level and the years of the related work
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])")
SENTENCE = "ek aurat ko tez bukhar hai aur use daure aa rahe hain aur sar dard"
SECTIONS = ("What BolDiary is, and what it is not", "How it is measured", "Results")
SECTIONS += ("What these numbers do not show", "How to reproduce", "The claims policy")
SPAN = "<!-- eval:{} -->{}<!-- /eval -->"
KEY = "nlu.heldout.red_present_strict"
DRAFT = "DRAFT: final numbers pending"


def doc(suite: str, name: str, metrics: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    failures = extra.pop("failures", [])
    return run_document(
        suite=suite,
        set_name=name,
        git_sha=SHA,
        created="",
        metrics=metrics,
        failures=failures,
        **extra,
    )


def nlu_run(label: str, sealed: bool = False) -> dict[str, Any]:
    names = [name for name, _ in docs_page.NLU_ROWS]
    rows = [
        rate_metric(f"nlu.{label}.{n}", n, i % 7, 10 + i, "higher") for i, n in enumerate(names)
    ]
    rows += [
        rate_metric(f"nlu.{label}.{k}.CH_FITS", "per sign", 1, 2, "higher")
        for k in ("sign", "flip")
    ]
    case = {"id": SECRETS[0], "sign": "CH_FITS", "klass": "miss"}
    lost = [failure(SECRETS[0], "miss", SECRETS[1])]
    return doc("nlu", label, rows, failures=lost, cases=[case], sealed=sealed)


def grid_run() -> dict[str, Any]:
    rows = (("bp", 9, 9), ("bp.plain", 4, 5), ("control.bp", 6, 6), ("control.bp.children", 3, 3))
    return doc(
        "numbers", "grid", [rate_metric(f"numbers.{n}", n, k, t, "higher") for n, k, t in rows]
    )


def speech_run() -> dict[str, Any]:
    wer = value_metric("speech.clean.wer", "word error rate", 0.25, 0.2, 0.3, 400, "lower")
    return doc(
        "speech", "speech-corpus", [wer, rate_metric("speech.clean.bp_exact", "bp", 7, 9, "higher")]
    )


def external_doc() -> dict[str, Any]:
    wer = value_metric("external.fleurs.wer", "wer", 0.3, 0.25, 0.35, 900, "lower")
    return doc("external", "fleurs", [wer])


def offline_doc(failed: bool = False) -> dict[str, Any]:
    lost = [{"suite": "speech", "set": "speech-corpus", "reason": "no stack"}] if failed else []
    runs = [nlu_run("dev"), nlu_run("heldout"), grid_run()]
    return merged_document(git_sha=SHA, created="", runs=runs, failed=lost)


def make_snapshot(status: str = "final") -> dict[str, Any]:
    docs = {"offline": offline_doc(), "speech": speech_run(), "external": external_doc()}
    docs |= {"validation": nlu_run("whatever-name"), "sealed": nlu_run("sealed", sealed=True)}
    base = doc("baseline", "all", nlu_run("heldout")["metrics"] + grid_run()["metrics"])
    notes = ["bp_holdout.before=3/6", "bp_holdout.after=5/6"]
    return eval_docs.build(docs, base, notes, status=status, created="fixture 1")


def empty_snapshot() -> dict[str, Any]:
    return eval_docs.build({}, None, [], status="draft", created="")


def leftover_numbers(text: str, snap: dict[str, Any]) -> list[str]:
    """Number tokens of `text` that no metric of the snapshot (as printed) and no policy count owns."""
    known = set(STATIC_NUMBERS) | set(re.findall(r"\d+", snap["created"]))
    for m in snap["metrics"]:
        known |= {str(m["n"]), f"{m['low']:.3f}", f"{m['high']:.3f}"}
        known |= {f"{100 * m['low']:.1f}", f"{100 * m['high']:.1f}"}
        known |= {str(m["k"])} if "k" in m else {f"{m['value']:.3f}"}
        known |= set(re.findall(r"\d+", f"{m['git_sha']} {m['id']}"))
    return [token for token in NUMBER.findall(text) if token not in known]


# --- the snapshot --------------------------------------------------------------------------------


def test_a_snapshot_holds_aggregate_metrics_only() -> None:
    snap = make_snapshot()
    text = eval_docs.dumps(snap)
    ids = {m["id"] for m in snap["metrics"]}
    assert not any(secret in text for secret in SECRETS)
    assert not [i for i in ids if ".sign." in i or ".flip." in i]
    assert {"nlu.dev.red_present_strict", "before.nlu.heldout.red_present_strict"} <= ids
    assert {"nlu.validation.red_present_strict", "nlu.sealed.red_present_strict"} <= ids
    assert {"numbers.bp", "numbers.control.bp"} <= ids
    assert not {"numbers.bp.plain", "numbers.control.bp.children"} & ids
    assert eval_docs.problems(snap) == [] and json.loads(text) == snap
    assert all(set(m) <= eval_docs.METRIC_KEYS for m in snap["metrics"])


@pytest.mark.parametrize("source", ["sealed", "validation"])
def test_a_sealed_or_validation_run_adds_its_aggregates_and_nothing_else(source: str) -> None:
    snap = eval_docs.build(
        {source: nlu_run("x", sealed=True)}, None, [], status="draft", created=""
    )
    assert {m["source"] for m in snap["metrics"]} == {source}
    assert {m["set"] for m in snap["metrics"]} == {source}
    assert all(m["id"].startswith(f"nlu.{source}.") for m in snap["metrics"])
    assert not any(secret in eval_docs.dumps(snap) for secret in SECRETS)


def test_a_partial_document_is_refused() -> None:
    with pytest.raises(SnapshotError, match="partial"):
        eval_docs.build({"offline": offline_doc(True)}, None, [], status="draft", created="")


@pytest.mark.parametrize("note", ["bp=3", "bp=7/6", "bp=1/0", "=3/6", "bp = 3/6", "bp=-1/6"])
def test_a_bad_note_is_refused(note: str) -> None:
    with pytest.raises(SnapshotError, match="expected KEY=K/N"):
        eval_docs.note_entry(note)


def test_a_note_carries_the_wilson_interval_of_its_counts() -> None:
    entry = eval_docs.note_entry("bp_holdout.before=3/6")
    low, high = wilson(3, 6)
    assert (entry["k"], entry["n"], entry["source"]) == (3, 6, "note")
    assert (entry["low"], entry["high"]) == (round(low, 6), round(high, 6))


@pytest.mark.parametrize(
    ("where", "value"),
    [("id", SENTENCE), ("set", "one two three four five"), ("suite", "बुखार"), ("text", SENTENCE)],
)
def test_a_metric_with_sentence_like_content_is_rejected(
    where: str, value: str, tmp_path: Path
) -> None:
    snap = make_snapshot()
    snap["metrics"][0] = {**snap["metrics"][0], where: value}  # "text" is an unknown field
    assert eval_docs.problems(snap)
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(snap), encoding="utf-8")
    with pytest.raises(SnapshotError):
        eval_docs.load(path)


def test_a_sentence_in_a_result_metric_id_is_rejected_at_build_time() -> None:
    sealed = nlu_run("sealed", sealed=True)
    sealed["metrics"].append(rate_metric(f"nlu.sealed.{SENTENCE}", "x", 1, 2, "higher"))
    with pytest.raises(SnapshotError, match="sentence"):
        eval_docs.build({"sealed": sealed}, None, [], status="draft", created="")


@pytest.mark.parametrize("bad", [{"created": SENTENCE}, {"extra": "x"}, {"status": "soon"}])
def test_the_top_of_a_snapshot_is_checked_too(bad: dict[str, str]) -> None:
    assert eval_docs.problems({**make_snapshot(), **bad})


# --- the page ------------------------------------------------------------------------------------


def test_the_page_is_deterministic_and_has_every_section() -> None:
    snap = make_snapshot()
    page = docs_page.render(snap)
    assert page == docs_page.render(json.loads(json.dumps(snap)))
    assert all(f"\n## {heading}\n" in page for heading in SECTIONS)
    assert page.count("\n### ") == len(docs_page.tables()) + 1  # the tables and the FLEURS list


def test_the_draft_line_shows_for_a_draft_snapshot_only() -> None:
    assert DRAFT in docs_page.render(make_snapshot("draft"))
    assert "DRAFT" not in docs_page.render(make_snapshot("final"))


def test_a_missing_metric_prints_pending_and_a_measure_prints_its_interval_and_units() -> None:
    page = docs_page.render(empty_snapshot())
    assert page.count("pending") > 100 and "### FLEURS" in page
    shown = docs_page.cell(external_doc()["metrics"][0])
    assert docs_page.cell(None) == "pending"
    assert shown == "0.300 (95% CI 0.250-0.350, 900 reference units)"


def test_every_number_of_the_page_comes_from_the_snapshot() -> None:
    snap = make_snapshot()
    page = docs_page.render(snap)
    assert NUMBER.findall(page) and leftover_numbers(page, snap) == []
    assert leftover_numbers(page + " a typed 777 here", snap) == ["777"]
    assert leftover_numbers(page.replace("3/6", "3/4096"), snap) == ["4096"]


# --- the markers ---------------------------------------------------------------------------------


def test_apply_changes_only_the_marked_spans_and_is_idempotent() -> None:
    snap = make_snapshot()
    cell = docs_page.cell(next(m for m in snap["metrics"] if m["id"] == KEY))
    text = f"Keep 12 and 50% here.\r\n| {SPAN.format(KEY, 'old 9/9')} |\n{SPAN.format('status', '')} end"
    want = text.replace("old 9/9", cell).replace("eval:status --><!--", "eval:status -->final<!--")
    got = eval_docs.apply_text(text, snap)
    assert got == want and eval_docs.apply_text(got, snap) == got
    assert eval_docs.apply_text("no markers 1/2", snap) == "no markers 1/2"


def test_a_marker_may_name_a_figure_that_is_pending_but_not_an_unknown_key() -> None:
    empty = empty_snapshot()
    assert eval_docs.apply_text(SPAN.format(KEY, "x"), empty) == SPAN.format(KEY, "pending")
    assert eval_docs.apply_text(SPAN.format("status", "x"), empty) == SPAN.format("status", DRAFT)
    with pytest.raises(SnapshotError, match="unknown KEY"):
        eval_docs.apply_text(SPAN.format("nlu.heldout.made_up", "x"), empty)


def test_the_apply_command_refuses_an_unknown_key_and_writes_nothing(
    tmp_path: Path, capsys: Any
) -> None:
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(eval_docs.dumps(make_snapshot()), encoding="utf-8")
    good, bad = tmp_path / "good.md", tmp_path / "bad.md"
    good.write_text(SPAN.format(KEY, "old"), encoding="utf-8")
    bad.write_text(SPAN.format("not_a_key", "old"), encoding="utf-8")
    assert eval_docs.main(["apply", "--snapshot", str(snapshot), str(good), str(bad)]) == 2
    assert good.read_text(encoding="utf-8") == SPAN.format(KEY, "old")
    assert "unknown KEY" in capsys.readouterr().err
    assert eval_docs.main(["apply", "--snapshot", str(snapshot), str(good)]) == 0
    assert "old" not in good.read_text(encoding="utf-8")


# --- the command line ----------------------------------------------------------------------------


def test_the_snapshot_and_render_commands_write_the_same_bytes_every_time(tmp_path: Path) -> None:
    given = {"offline": offline_doc(), "speech": speech_run(), "sealed": nlu_run("sealed", True)}
    given["baseline"] = doc("baseline", "all", nlu_run("heldout")["metrics"])
    argv = ["snapshot", "--created", "fixture 1", "--note", "bp_holdout.before=3/6"]
    for name, body in given.items():
        results.write_json(tmp_path / f"{name}.json", body)
        argv.append(f"--{name}={tmp_path / f'{name}.json'}")
    outs = [tmp_path / "a.json", tmp_path / "b.json"]
    assert [eval_docs.main([*argv, "--out", str(out)]) for out in outs] == [0, 0]
    assert outs[0].read_bytes() == outs[1].read_bytes()
    snap = eval_docs.load(outs[0])
    assert snap["status"] == "draft" and "bp_holdout.before" in {m["id"] for m in snap["metrics"]}
    page = tmp_path / "EVAL.md"
    assert eval_docs.main(["render", "--snapshot", str(outs[0]), "--out", str(page)]) == 0
    assert page.read_text(encoding="utf-8") == docs_page.render(snap)


def test_a_missing_or_broken_input_exits_two_without_a_traceback(
    tmp_path: Path, capsys: Any
) -> None:
    broken, out = tmp_path / "broken.json", str(tmp_path / "x")
    broken.write_text("{not json", encoding="utf-8")
    assert eval_docs.main(["render", "--snapshot", str(tmp_path / "none.json"), "--out", out]) == 2
    assert eval_docs.main(["render", "--snapshot", str(broken), "--out", out]) == 2
    assert eval_docs.main(["snapshot", "--offline", str(broken), "--out", out]) == 2
    assert capsys.readouterr().err.count("eval_docs:") == 3


# --- the committed files -------------------------------------------------------------------------


def test_the_committed_page_is_what_the_committed_snapshot_renders() -> None:
    snap = eval_docs.load(ROOT / "docs" / "eval-snapshot.json")
    page = (ROOT / "docs" / "EVAL.md").read_text(encoding="utf-8")
    assert page == docs_page.render(snap), "run: make eval-docs"
    assert leftover_numbers(page, snap) == []
    assert (DRAFT in page) == (snap["status"] == "draft")


@pytest.mark.parametrize("name", ["README.md", "docs/deck/deck.md"])
def test_the_marked_numbers_of_the_readme_and_the_deck_are_current(name: str) -> None:
    snap = eval_docs.load(ROOT / "docs" / "eval-snapshot.json")
    text = (ROOT / name).read_text(encoding="utf-8")
    assert eval_docs.MARKER.search(text), f"{name} has no eval marker"
    assert eval_docs.apply_text(text, snap) == text, "run: make eval-docs"
