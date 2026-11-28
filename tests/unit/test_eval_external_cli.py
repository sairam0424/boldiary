"""`scripts/eval_external.py fetch` end to end on a tiny fake dataset: no socket, no real FLEURS data.

The opener is injected; the fake dataset is three silent clips and three sentences that are golden
blood-pressure cases (``tests/support/fleurs_world.py``). The ``run`` command is in
``test_eval_external_run.py``.
"""

from pathlib import Path

import pytest
from scripts.eval_external import main
from tests.support.fleurs_world import BASE, SAID, World, make_tsv


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_fetch_downloads_verifies_extracts_and_skips_what_is_already_verified(world, capsys):
    assert world.fetch() == 0
    assert len(world.calls) == 2
    assert sorted(path.name for path in (world.cache / "test").iterdir()) == sorted(SAID)
    assert sorted(path.name for path in world.cache.iterdir()) == [
        "clips.txt",
        "test",
        "test.tar.gz",
        "test.tsv",
    ]
    assert world.cache.stat().st_mode & 0o777 == 0o700
    assert (world.cache / "clips.txt").read_text("utf-8").split() == sorted(SAID)
    capsys.readouterr()
    assert world.fetch() == 0
    assert len(world.calls) == 2  # nothing downloaded the second time
    assert "already verified" in capsys.readouterr().err


def test_fetch_replaces_a_cached_file_that_no_longer_matches(world):
    assert world.fetch() == 0
    archive = world.cache / "test.tar.gz"
    archive.write_bytes(archive.read_bytes()[:-1] + b"X")
    assert world.fetch() == 0
    assert (
        len(world.calls) == 3 and archive.read_bytes() == world.served[f"{BASE}/audio/test.tar.gz"]
    )


def test_fetch_refuses_a_download_that_differs_from_the_manifest(world, capsys):
    world.served[f"{BASE}/test.tsv"] = make_tsv() + b"x"
    assert world.fetch() == 1
    assert "test.tsv" in capsys.readouterr().err
    assert not (world.cache / "test.tsv").exists() and not (world.cache / "test.tsv.part").exists()


def test_fetch_offline_exits_2_with_a_clear_message(world, capsys):
    world.offline = True
    assert world.fetch() == 2
    err = capsys.readouterr().err
    # the cache path (a pytest folder named after this test) is in the other message, so look
    # for the words only the network message has, and for the other message's absence
    assert "cannot download (offline or the server is unreachable)" in err
    assert "no route to host" in err
    assert "cannot write to the cache" not in err
    assert not list(world.cache.glob("*.part"))


def test_fetch_with_a_cache_path_that_is_a_file_exits_2_before_any_download(world, capsys):
    world.cache.parent.mkdir(parents=True)
    world.cache.write_text("not a directory", encoding="utf-8")
    assert world.fetch() == 2
    err = capsys.readouterr().err
    assert "cannot write to the cache" in err and str(world.cache) in err
    assert "cannot download" not in err
    assert world.calls == [] and world.cache.read_text(encoding="utf-8") == "not a directory"


def test_a_manifest_error_exits_1_for_both_commands(world, tmp_path, capsys):
    world.manifest.write_text('{"dataset": "x"}', encoding="utf-8")
    assert world.fetch() == 1 and "missing field" in capsys.readouterr().err
    assert main(["run", *world.args()]) == 1
