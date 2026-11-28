"""Fake suite runners and a launcher for the orchestrator tests (no extractor, no network)."""

from pathlib import Path

from scripts.eval import Runners, main
from scripts.evalkit.results import rate_metric, run_document

MARKER = "MARKERWORD"
SHA = "f" * 40


def fake_run(suite, set_name, *names, sealed=None, failures=()):
    """A valid run document with one K of N metric per name, as a suite runner returns it."""
    metrics = [
        rate_metric(f"{suite}.{set_name}.{name}", name.replace("_", " "), 3, 4, "higher")
        for name in names
    ]
    extra = {} if sealed is None else {"sealed": sealed}
    return run_document(
        suite=suite,
        set_name=set_name,
        git_sha="runner-sha",
        created="runner-time",
        metrics=metrics,
        failures=list(failures),
        **extra,
    )


class Fakes:
    """Fake suite runners that record what they were asked for; `fail` names suites to break."""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = set(fail)

    def nlu(self, path, sealed=False):
        self.calls.append(("nlu", Path(path).name))
        if "nlu" in self.fail:
            raise RuntimeError("the set is unreadable")
        label = Path(path).stem.removeprefix("nlu-")
        return fake_run("nlu", label, "red_present_strict", "absent_false_alarm")

    def numbers(self, jobs):
        self.calls.append(("numbers", jobs))
        if "numbers" in self.fail:
            raise RuntimeError("the grid crashed")
        return fake_run("numbers", "grid", "bp")

    def speech(self, url):
        self.calls.append(("speech", url))
        if "speech" in self.fail:
            raise OSError("cannot reach the stack")
        return fake_run("speech", "speech-corpus", "clean_wer")

    def runners(self):
        return Runners(nlu=self.nlu, numbers=self.numbers, speech=self.speech)


def run_main(tmp_path, argv, fakes, capsys):
    """Run the orchestrator with `fakes`; the exit code, the file it wrote and what it printed."""
    out = tmp_path / "results" / "latest.json"
    code = main([*argv, "--out", str(out)], runners=fakes.runners(), git_sha=lambda: SHA)
    return code, out, capsys.readouterr()
