"""The extractor's tables are built on a background thread at start-up, off the readiness path."""

import logging
import threading
from dataclasses import replace
from pathlib import Path

from app import main
from app.config import load_settings
from app.domain import lexicon
from app.domain.extract import extract
from fastapi.testclient import TestClient
from tests.support.clock import NOW

WAIT_S = 10


def _app(tmp_path: Path):
    settings = replace(load_settings({}), model_dir=tmp_path / "none", data_dir=tmp_path)
    return main.create_app(settings)


def _join_warm_up_threads() -> None:
    for thread in threading.enumerate():
        if thread.name == main.WARM_THREAD_NAME:
            thread.join(WAIT_S)


def _boom(*_args, **_kwargs):
    raise RuntimeError("the patient said खून आ रहा है")


def test_a_failed_warm_up_is_logged_by_class_only(monkeypatch, caplog):
    monkeypatch.setattr(main, "extract", _boom)
    with caplog.at_level(logging.DEBUG, logger=main.log.name):
        main._warm_extractor(lambda: NOW)
    assert [r.levelno for r in caplog.records] == [logging.WARNING]
    record = caplog.records[0]
    assert "RuntimeError" in record.getMessage() and record.exc_info is None
    assert "patient" not in record.getMessage() and "खून" not in record.getMessage()


def test_a_failing_clock_does_not_escape_the_warm_up(caplog):
    with caplog.at_level(logging.DEBUG, logger=main.log.name):
        main._warm_extractor(lambda: 1 // 0)
    assert "ZeroDivisionError" in caplog.text


def test_warm_up_builds_what_the_first_request_would_build():
    lexicon._compile.cache_clear()
    lexicon._index_for.cache_clear()
    main._warm_extractor(lambda: NOW)
    assert lexicon._compile.cache_info().currsize > 7000
    built = lexicon._index_for.cache_info()
    assert built.currsize >= 4  # the signs of each visit type, and of none chosen
    for visit_type in ("antenatal", "newborn", "child", None):
        extract("बुखार नहीं है और खून आ रहा है", NOW, visit_type)
    assert lexicon._index_for.cache_info().misses == built.misses


def test_start_up_does_not_wait_for_the_warm_up(monkeypatch, tmp_path):
    started, release = threading.Event(), threading.Event()
    ran_on: list[threading.Thread] = []

    def slow(_clock):
        ran_on.append(threading.current_thread())
        started.set()
        release.wait(WAIT_S)

    monkeypatch.setattr(main, "_warm_extractor", slow)
    try:
        with TestClient(_app(tmp_path)) as client:
            assert started.wait(WAIT_S)
            assert not release.is_set()  # start-up is complete while the warm-up still runs
            assert client.get("/healthz").status_code == 200
    finally:
        release.set()
    ran_on[0].join(WAIT_S)
    assert ran_on[0].name == main.WARM_THREAD_NAME and ran_on[0].daemon
    assert not ran_on[0].is_alive()


def test_a_failing_warm_up_does_not_stop_start_up(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(main, "extract", _boom)
    with caplog.at_level(logging.DEBUG, logger=main.log.name):
        with TestClient(_app(tmp_path)) as client:
            assert client.get("/healthz").status_code == 200
        _join_warm_up_threads()
    assert "RuntimeError" in caplog.text and "patient" not in caplog.text
