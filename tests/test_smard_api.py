"""Tests für den SMARD-Abruf, ohne echte Internetverbindung.

``fetch_json`` wird durch einen kleinen Schein-Server ersetzt, der zwei
Wochen mit Stundenwerten liefert (inklusive Zeitumstellung im Oktober).
"""

import pandas as pd
import pytest
import requests

from energiewende.data import smard_api
from energiewende.data.exceptions import SmardConnectionError
from energiewende.data.loader import load_files

# Montag, 21.10.2024 00:00 Ortszeit = 20.10.2024 22:00 UTC
WEEK1 = int(pd.Timestamp("2024-10-20 22:00", tz="UTC").timestamp() * 1000)
HOUR = 3_600_000
WEEK2 = WEEK1 + 7 * 24 * HOUR


@pytest.fixture
def fake_smard(monkeypatch):
    """Ersetzt SMARD durch feste Antworten und zählt die Abrufe."""
    calls = []

    def fake_fetch(url):
        calls.append(url)
        if "DE-AT-LU" in url:
            return None                      # gibt es nicht mehr
        if "index_" in url:
            return {"timestamps": [WEEK1, WEEK2]}
        start = int(url.rsplit("_", 1)[1].removesuffix(".json"))
        step = HOUR // 4 if "quarterhour" in url else HOUR
        count = 169 * HOUR // step
        data = {"series": [[start + i * step, 1000.5]
                           for i in range(count)]}
        if start == WEEK2:                   # Zukunft noch ohne Wert
            data["series"][-5:] = [[ts, None] for ts, _ in
                                   data["series"][-5:]]
        if "4169" in url:                    # Preise auch negativ
            data["series"][3][1] = -12.25
        return data

    monkeypatch.setattr(smard_api, "fetch_json", fake_fetch)
    return calls


def test_update_writes_files_the_loader_understands(tmp_path, fake_smard):
    result = smard_api.update(tmp_path, start_year=2024)
    names = sorted(path.name.split("_2")[0] for path in result.files)
    assert names == ["Gro_handelspreise", "Realisierte_Erzeugung",
                     "Realisierter_Stromverbrauch"]
    assert result.missing == ["Deutschland/Österreich/Luxemburg"]
    data, info = load_files(result.files)
    assert not info.skipped
    assert any("Viertelstunde" in path.name for path in result.files)
    assert data["solar"].iloc[0] == pytest.approx(1000.5)
    assert data["price_de_lu"].min() == pytest.approx(-12.25)
    # 27.10.2024 hat 25 Stunden: kein Zeitpunkt doppelt, keiner verloren
    assert data.index.is_unique
    assert len(data) == (2 * 168 + 1) * 4 - 5


def test_second_update_only_reloads_newest_weeks(tmp_path, fake_smard):
    smard_api.update(tmp_path, start_year=2024)
    first_calls = len(fake_smard)
    fake_smard.clear()
    result = smard_api.update(tmp_path, start_year=2024)
    weekly = [url for url in fake_smard if "index" not in url]
    assert len(weekly) == result.downloads
    assert len(weekly) <= first_calls
    assert len(list(tmp_path.glob("*.csv"))) == 3


def test_progress_and_status(tmp_path, fake_smard):
    steps = []
    smard_api.update(tmp_path, start_year=2024,
                     progress=lambda done, total: steps.append(done))
    assert steps[-1] == len(steps)
    assert smard_api.last_update(tmp_path) is not None
    assert not smard_api.needs_update(tmp_path, interval=3600)
    assert smard_api.needs_update(tmp_path / "leer")


def test_german_number_format():
    assert smard_api._german(1234.5) == "1.234,50"
    assert smard_api._german(-0.25) == "-0,25"


def test_connection_error_is_translated(monkeypatch):
    def broken(*_args, **_kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(smard_api._session(), "get", broken)
    with pytest.raises(SmardConnectionError, match="nicht erreichbar"):
        smard_api.fetch_json("https://www.smard.de/x.json")


def test_source_note_uses_date_of_last_update(tmp_path, monkeypatch,
                                              fake_smard):
    from energiewende import config

    monkeypatch.setattr(config, "SMARD_LIVE_DIR", tmp_path)
    assert config.data_retrieved() == config.MANUAL_DATA_RETRIEVED
    smard_api.update(tmp_path, start_year=2024)
    today = pd.Timestamp.now(tz=config.LOCAL_TIMEZONE).strftime("%d.%m.%Y")
    assert config.data_retrieved() == today
    assert today in config.source_note()


def test_failed_write_keeps_old_files(tmp_path, fake_smard, monkeypatch):
    before = smard_api.update(tmp_path, start_year=2024).files

    def full_disk(*_args, **_kwargs):
        raise OSError("voll")

    monkeypatch.setattr(pd.DataFrame, "to_csv", full_disk)
    with pytest.raises(OSError):
        smard_api.update(tmp_path, start_year=2024)
    assert sorted(tmp_path.glob("*.csv")) == sorted(before)
