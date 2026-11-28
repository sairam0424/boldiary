import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "guard_tests.sh"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@e.x", "-c", "core.hooksPath=/dev/null"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run([*GIT, *args], cwd=repo, check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "scripts" / "guard_tests.sh").write_text(SCRIPT.read_text())
    (tmp_path / "tests" / "a.py").write_text("def test_a():\n    assert True\n")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init")
    return tmp_path


def _run(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", "scripts/guard_tests.sh"], cwd=repo, capture_output=True, text=True, check=False
    )


def test_clean_tree_passes(repo):
    assert _run(repo).returncode == 0


def test_edited_test_file_fails_and_is_listed(repo):
    (repo / "tests" / "a.py").write_text("def test_a():\n    assert False\n")
    result = _run(repo)
    assert result.returncode == 1
    assert "tests/a.py" in result.stdout
