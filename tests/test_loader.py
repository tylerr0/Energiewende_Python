"""Tests für energiewende.data.loader (Generator, Import, Fehlerfälle).

Enthält den Integrationstest Import -> Bereinigung mit den Fixture-Dateien
inklusive Zeitumstellung im Oktober.
"""

import inspect

import pandas as pd
import pytest

from conftest import FIXTURES, GENERATION_FILE, PRICE_FILE, PRICE_SWITCH_FILE
from energiewende.data.exceptions import DataImportError, InvalidFormatError
from energiewende.data.loader import (
    count_rows,
    inspect_file,
    iter_chunks,
    load_file,
    load_files,
)


def test_iter_chunks_is_generator():
    _, columns = inspect_file(GENERATION_FILE)
    chunks = iter_chunks(GENERATION_FILE, columns, chunksize=100)
    assert inspect.isgenerator(chunks)
    sizes = [len(chunk) for chunk in chunks]
    assert sizes[:6] == [100] * 6
    assert sum(sizes) == count_rows(GENERATION_FILE) == 676


def test_iter_chunks_rejects_bad_chunksize():
    _, columns = inspect_file(GENERATION_FILE)
    with pytest.raises(ValueError):
        next(iter_chunks(GENERATION_FILE, columns, chunksize=0))


def test_load_file_generation():
    data, info, missing = load_file(GENERATION_FILE, chunksize=200)
    assert info.category == "generation"
    assert data.index.is_unique and data.index.is_monotonic_increasing
    # 7 Tage * 96 Viertelstunden + 4 zusätzliche durch die Zeitumstellung
    assert len(data) == 676
    assert all(dtype == "float64" for dtype in data.dtypes)
    # Kernenergie ist in der Fixture komplett „-“
    assert missing == 676
    assert data["nuclear"].isna().all()


def test_load_files_merges_categories(week_files):
    progress = []
    data, info = load_files(week_files, chunksize=150,
                            on_progress=lambda p, _: progress.append(p))
    assert info.rows == len(data) == 676
    assert {"solar", "load", "price_de_lu", "renewable_share"} <= set(data)
    # Preise sind stündlich: nur jede vierte Viertelstunde hat einen Wert
    assert data["price_de_lu"].notna().sum() == 169
    assert progress[-1] == pytest.approx(1.0)
    assert progress == sorted(progress)
    assert not info.skipped


def test_load_files_skips_broken_files():
    files = [GENERATION_FILE, FIXTURES / "leer.csv",
             FIXTURES / "wetterdaten.csv"]
    data, info = load_files(files)
    assert len(info.files) == 1
    assert set(info.skipped) == {FIXTURES / "leer.csv",
                                 FIXTURES / "wetterdaten.csv"}
    assert not data.empty


def test_load_files_all_broken_raises():
    with pytest.raises(DataImportError, match="Keine Datei"):
        load_files([FIXTURES / "leer.csv"])


def test_load_files_without_files_raises():
    with pytest.raises(DataImportError):
        load_files([])


def test_missing_file_raises(tmp_path):
    with pytest.raises(DataImportError, match="nicht gelesen"):
        load_file(tmp_path / "gibt_es_nicht.csv")


def test_empty_file_raises():
    with pytest.raises(DataImportError, match="leer"):
        load_file(FIXTURES / "leer.csv")


def test_wrong_separator_raises():
    with pytest.raises(InvalidFormatError):
        load_file(FIXTURES / "falsches_trennzeichen.csv")


def test_wrong_date_format_raises():
    with pytest.raises(InvalidFormatError, match="TT.MM.JJJJ"):
        load_file(FIXTURES / "Realisierte_Erzeugung_falsches_datum.csv")


def test_header_only_file_raises(tmp_path):
    path = tmp_path / "Realisierte_Erzeugung_kopf.csv"
    path.write_text(
        "Datum von;Datum bis;Photovoltaik [MWh] Originalauflösungen\n",
        encoding="utf-8",
    )
    with pytest.raises(DataImportError, match="keine Daten"):
        load_file(path)


def test_price_file_switches_to_quarter_hours():
    data, _, _ = load_file(PRICE_SWITCH_FILE)
    before = data.loc[: pd.Timestamp("2025-09-30 21:59", tz="UTC")]
    after = data.loc[pd.Timestamp("2025-09-30 22:00", tz="UTC"):]
    assert before["price_de_lu"].notna().sum() == 24
    assert after["price_de_lu"].notna().sum() == 96


def test_price_file_hourly_with_october_switch():
    data, _, _ = load_file(PRICE_FILE)
    assert len(data) == 169 and data.index.is_unique
