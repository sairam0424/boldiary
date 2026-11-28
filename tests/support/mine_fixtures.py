"""Shared pieces of the mining tests: a small DEV set, a results file over it, a workspace."""

import json

from scripts.eval_mine import main
from scripts.evalkit import results
from scripts.evalkit.results import failure, merged_document, rate_metric, run_document

TEXTS = {
    "D1": "खून नहीं रुक रहा",
    "D2": "बच्चे को दौरे पड़ रहे हैं",
    "D3": "सांस तेज़ चल रही है",
    "D4": "पेट में तेज़ दर्द है",
    "D5": "बुखार नहीं है",
    "D6": "पिछले हफ्ते दौरे पड़े थे",
    "D7": "हूँ अं हाँ",
    "D8": "अगर दौरे पड़ें तो अस्पताल जाना",
    "D9": "बच्चे के शरीर पर दाने हैं",
}


def mention(sign, status):
    return {"sign": sign, "status": status}


def case(case_id, mentions, visit_type="antenatal"):
    return {
        "id": case_id,
        "text": TEXTS[case_id],
        "visit_type": visit_type,
        "target": "none",
        "mentions": mentions,
    }


DEV_CASES = [
    case("D1", [mention("ANC_BLEEDING", "present")]),
    case("D2", [mention("NB_CONVULSION", "present")], "newborn"),
    case("D3", [mention("NB_BREATHING", "present")], "newborn"),
    case("D4", [mention("ANC_SEVERE_ABD_PAIN", "present")]),
    case("D5", [mention("ANC_FEVER", "absent")]),
    case("D6", [mention("ANC_FITS", "past")]),
    case("D7", []),
    case("D8", [mention("ANC_FITS", "hypothetical")]),
    case("D9", [mention("NB_PUSTULES", "present")], "newborn"),
]
FAILURES = [  # in the order the scorer lists them: by class, then by case
    ("D1", "missed"),
    ("D2", "missed"),
    ("D3", "missed"),
    ("D4", "missed"),
    ("D9", "missed"),
    ("D5", "false-alarm"),
    ("D6", "silent"),
    ("D8", "over-alarm"),
    ("D7", "normal-false-alarm"),
]


def dev_file(tmp_path, name="nlu-dev.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"version": 1, "cases": DEV_CASES}, ensure_ascii=False), "utf-8")
    return path


def dev_run(dev_path, set_name="dev", sealed=False, failures=FAILURES):
    return run_document(
        suite="nlu",
        set_name=set_name,
        git_sha="abc",
        created="",
        metrics=[rate_metric(f"nlu.{set_name}.absent_false_alarm", "x", 1, 5, "lower")],
        failures=[failure(case_id, klass, "detail") for case_id, klass in failures],
        sealed=sealed,
        set_path=str(dev_path),
    )


def results_file(tmp_path, *runs, name="latest.json"):
    path = tmp_path / name
    results.write_json(path, merged_document(git_sha="abc", created="", runs=runs, failed=[]))
    return path


def build_workspace(tmp_path):
    """A DEV set file, a results file over it and the folders the miner writes to."""
    dev = dev_file(tmp_path)
    latest = results_file(tmp_path, dev_run(dev))
    return {
        "dev": dev,
        "latest": latest,
        "candidates": tmp_path / "candidates",
        "golden": tmp_path / "golden",
        "tmp": tmp_path,
    }


def mine(ws, *extra):
    """Run the miner over the workspace's results into its candidates folder."""
    return main(["--results", str(ws["latest"]), "--candidates-dir", str(ws["candidates"]), *extra])


def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
