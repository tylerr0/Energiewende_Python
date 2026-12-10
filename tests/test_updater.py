"""Tests für den Abruf im Hintergrund (web/updater.py)."""

import threading
import time

import pytest

from energiewende.data.exceptions import SmardConnectionError
from energiewende.web import updater


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(updater, "_status", updater.Status())


def _wait():
    for _ in range(200):
        if not updater.status().running:
            return
        time.sleep(0.01)
    pytest.fail("Abruf wurde nicht beendet")


def test_start_does_not_block_and_runs_only_once(monkeypatch):
    release = threading.Event()

    def slow(progress):
        progress(1, 2)
        release.wait(5)

    monkeypatch.setattr(updater.smard_api, "update", slow)
    assert updater.start() is True
    assert updater.status().running
    assert updater.start() is False
    release.set()
    _wait()
    assert updater.status().finished == 1


@pytest.mark.parametrize("error", [SmardConnectionError("offline"),
                                   ValueError("kaputt")])
def test_error_ends_run_and_pauses_automatic(monkeypatch, error):
    def broken(progress):
        raise error

    monkeypatch.setattr(updater.smard_api, "update", broken)
    updater.start()
    _wait()
    assert updater.status().error
    assert updater.status().finished == 0
    assert not updater.may_retry()
