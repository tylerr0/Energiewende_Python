"""Gemeinsame pytest-Fixtures: Pfade zu den Beispieldateien und Testdaten.

Die Dateien unter tests/fixtures/ werden mit scripts/make_fixtures.py
erzeugt (künstliche Werte im echten SMARD-Format).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FIXTURES = ROOT / "tests" / "fixtures"
GENERATION_FILE = (
    FIXTURES / "Realisierte_Erzeugung_202410210000_202410272359_"
    "Viertelstunde.csv"
)
CONSUMPTION_FILE = (
    FIXTURES / "Realisierter_Stromverbrauch_202410210000_202410272359_"
    "Viertelstunde.csv"
)
PRICE_FILE = (
    FIXTURES / "Gro_handelspreise_202410210000_202410272359_Stunde.csv"
)
PRICE_SWITCH_FILE = (
    FIXTURES / "Gro_handelspreise_202509300000_202510012359_"
    "Viertelstunde.csv"
)


@pytest.fixture(scope="session")
def week_files() -> list[Path]:
    """Die drei Fixture-Dateien der Oktoberwoche 2024."""
    return [GENERATION_FILE, CONSUMPTION_FILE, PRICE_FILE]


@pytest.fixture(scope="session")
def week_data(week_files):
    """Geladener und bereinigter Datenbestand der Oktoberwoche 2024."""
    from energiewende.data.loader import load_files

    data, _ = load_files(week_files)
    return data


@pytest.fixture
def yearly_data() -> pd.DataFrame:
    """Künstliche Stundenwerte über mehrere Jahre mit steigendem EE-Anteil.

    Der EE-Anteil steigt jedes Jahr um genau 5 Prozentpunkte (30 % im
    Jahr 2015), damit Regression und Jahresanteile per Hand prüfbar sind.
    """
    local = pd.date_range(
        "2015-01-01", "2020-12-31 23:00", freq="1h", tz="Europe/Berlin"
    )
    index = local.tz_convert("UTC")
    share = 0.30 + 0.05 * (local.year - 2015)
    total = 1000.0
    hour = local.hour.to_numpy()
    solar_factor = np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None)
    renewable = share * total
    data = pd.DataFrame(
        {
            "solar": renewable * 0.6 * solar_factor,
            "wind_onshore": np.nan,
            "lignite": np.nan,
            "price_de_lu": 80 - 300 * (share - 0.3) - 20 * solar_factor,
            "load": 1200.0,
        },
        index=index,
    )
    data["wind_onshore"] = renewable - data["solar"]
    data["lignite"] = total - renewable
    data.index.name = "timestamp"
    from energiewende.data.cleaner import add_derived_columns

    return add_derived_columns(data)
