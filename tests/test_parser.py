"""Tests für energiewende.data.parser (Regex, Spaltennamen)."""

from datetime import datetime
from pathlib import Path

import pytest

from energiewende.data.exceptions import InvalidFormatError
from energiewende.data.parser import (
    clean_column_name,
    detect_category_from_header,
    detect_file_type,
    normalize_columns,
)


@pytest.mark.parametrize(
    ("name", "category", "resolution"),
    [
        ("Realisierte_Erzeugung_201501010000_202002010000_Viertelstunde.csv",
         "generation", "Viertelstunde"),
        ("Realisierter_Stromverbrauch_202002020000_202701010000_"
         "Viertelstunde.csv", "consumption", "Viertelstunde"),
        ("Gro_handelspreise_201501010000_202002010000_Stunde.csv",
         "price", "Stunde"),
        ("Großhandelspreise_202503020000_202701010000_Viertelstunde (1).csv",
         "price", "Viertelstunde"),
    ],
)
def test_detect_file_type_from_name(name, category, resolution):
    info = detect_file_type(Path(name))
    assert info.category == category
    assert info.resolution == resolution


def test_detect_file_type_reads_period():
    info = detect_file_type(
        Path("Realisierte_Erzeugung_201501010000_202002010000_"
             "Viertelstunde.csv")
    )
    assert info.start == datetime(2015, 1, 1)
    assert info.end == datetime(2020, 2, 1)


def test_detect_file_type_falls_back_to_header():
    header = ["Datum von", "Datum bis", "Netzlast [MWh] Originalauflösungen"]
    info = detect_file_type(Path("umbenannt.csv"), header)
    assert info.category == "consumption"
    assert info.start is None


def test_detect_file_type_unknown_raises():
    with pytest.raises(InvalidFormatError, match="nicht erkannt"):
        detect_file_type(Path("wetter.csv"), ["Datum", "Temperatur"])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Photovoltaik [MWh] Originalauflösungen", "Photovoltaik"),
        ("Wind Onshore [MWh] Berechnete Auflösungen", "Wind Onshore"),
        ("Deutschland/Luxemburg [€/MWh] Originalauflösungen",
         "Deutschland/Luxemburg"),
        ("Datum von", "Datum von"),
    ],
)
def test_clean_column_name(raw, expected):
    assert clean_column_name(raw) == expected


def test_detect_category_from_header_none():
    assert detect_category_from_header(["a", "b"]) is None


def test_normalize_columns_maps_and_drops():
    header = [
        "Datum von",
        "Datum bis",
        "Netzlast [MWh] Originalauflösungen",
        "Pumpspeicher [MWh] Originalauflösungen",
        "Residuallast [MWh] Originalauflösungen",
    ]
    mapping = normalize_columns(header, "consumption")
    assert set(mapping.values()) == {"start", "end", "load", "residual_load"}


def test_normalize_columns_wrong_separator():
    header = ["Datum von,Datum bis,Photovoltaik [MWh]"]
    with pytest.raises(InvalidFormatError, match="Trennzeichen"):
        normalize_columns(header, "generation")


def test_normalize_columns_without_values():
    with pytest.raises(InvalidFormatError, match="Messspalten"):
        normalize_columns(["Datum von", "Datum bis", "x"], "generation")
