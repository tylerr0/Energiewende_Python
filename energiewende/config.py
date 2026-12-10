"""Zentrale Konfiguration: Pfade, Spaltenzuordnung, Farben, Schwellwerte.

Alle Konstanten, die mehr als ein Modul braucht, stehen hier. Wer das
SMARD-Format anpassen muss (z. B. weil sich Spaltennamen ändern), muss
nur diese Datei ändern.

Verantwortlich: Rolle 1 (Daten)
"""

import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# --------------------------------------------------------------------------
# Pfade
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Ordner, in dem das Team die SMARD-Downloads ablegt (siehe README).
# Beide Ordner werden im Dateidialog als Startordner angeboten.
# Optional per Umgebungsvariable ENERGIEWENDE_DATA_DIR überschreibbar.
_ENV_DATA_DIR = os.environ.get("ENERGIEWENDE_DATA_DIR")
# Ziel der automatischen SMARD-Abfrage (siehe data/smard_api.py). Steht
# vor den manuellen Ordnern, weil diese Daten am aktuellsten sind.
SMARD_LIVE_DIR = PROJECT_ROOT / "data" / "smard_live"
DATA_DIRS = tuple(
    [Path(_ENV_DATA_DIR)] if _ENV_DATA_DIR else []
) + (
    SMARD_LIVE_DIR,
    PROJECT_ROOT / "Energiewende_Python_Daten",
    PROJECT_ROOT / "data" / "raw",
)
FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures"
# Beispieldaten für die Offline-Demo (künstliche Werte im SMARD-Format)
DEMO_FILES = tuple(
    FIXTURE_DIR / name
    for name in (
        "Realisierte_Erzeugung_202410210000_202410272359_Viertelstunde.csv",
        "Realisierter_Stromverbrauch_202410210000_202410272359_"
        "Viertelstunde.csv",
        "Gro_handelspreise_202410210000_202410272359_Stunde.csv",
    )
)
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "analyzer.log"

# --------------------------------------------------------------------------
# CSV-Format des SMARD-Downloadcenters
# --------------------------------------------------------------------------
CSV_SETTINGS = {
    "sep": ";",
    "encoding": "utf-8-sig",  # SMARD-Dateien können ein BOM enthalten
    "dtype": str,             # Zahlen werden erst im Cleaner umgewandelt
    "keep_default_na": False,
}
CHUNK_SIZE = 50_000           # Zeilen pro Chunk beim Einlesen
MISSING_VALUE = "-"           # SMARD schreibt fehlende Werte als "-"
DATE_FORMAT = "%d.%m.%Y %H:%M"
LOCAL_TIMEZONE = "Europe/Berlin"

# Ab diesem Zeitpunkt liefert SMARD Day-Ahead-Preise viertelstündlich,
# davor stündlich. Preisanalysen rechnen deshalb immer auf Stundenbasis.
PRICE_QUARTER_HOUR_START = "2025-10-01"

# --------------------------------------------------------------------------
# SMARD-Schnittstelle (dieselben Daten wie im Downloadcenter, als JSON)
# --------------------------------------------------------------------------
SMARD_API_URL = "https://www.smard.de/app/chart_data"
SMARD_START_YEAR = 2015       # ab diesem Jahr wird abgerufen
SMARD_TIMEOUT = 20            # Sekunden pro Anfrage
SMARD_WORKERS = 6             # parallele Anfragen (Server schonen)
SMARD_UPDATE_INTERVAL = 3600  # Sekunden bis zur nächsten Aktualisierung

# Kategorie -> (SMARD-Spaltenname, Filter-ID, Region). Die Spaltennamen
# sind dieselben wie in den CSV-Dateien, damit Parser und Cleaner die
# abgerufenen Daten genauso verarbeiten wie einen manuellen Download.
SMARD_SERIES = {
    "generation": (
        ("Biomasse", 4066, "DE"),
        ("Wasserkraft", 1226, "DE"),
        ("Wind Offshore", 1225, "DE"),
        ("Wind Onshore", 4067, "DE"),
        ("Photovoltaik", 4068, "DE"),
        ("Sonstige Erneuerbare", 1228, "DE"),
        ("Kernenergie", 1224, "DE"),
        ("Braunkohle", 1223, "DE"),
        ("Steinkohle", 4069, "DE"),
        ("Erdgas", 4071, "DE"),
        ("Pumpspeicher", 4070, "DE"),
        ("Sonstige Konventionelle", 1227, "DE"),
    ),
    "consumption": (
        ("Netzlast", 410, "DE"),
        ("Residuallast", 4359, "DE"),
    ),
    "price": (
        ("Deutschland/Luxemburg", 4169, "DE-LU"),
        ("Deutschland/Österreich/Luxemburg", 4169, "DE-AT-LU"),
    ),
}
SMARD_FILE_PREFIX = {
    "generation": "Realisierte_Erzeugung",
    "consumption": "Realisierter_Stromverbrauch",
    "price": "Gro_handelspreise",
}
SMARD_UNITS = {"generation": "MWh", "consumption": "MWh",
               "price": "€/MWh"}
# Erzeugung und Verbrauch in Viertelstunden (über 400.000 Zeilen seit
# 2015, wie im Konzept), Preise stündlich (vor 10/2025 gibt es nur
# Stundenpreise; danach liefert SMARD in "hour" den Stundenmittelwert).
SMARD_RESOLUTION = {"generation": "quarterhour",
                    "consumption": "quarterhour", "price": "hour"}

# --------------------------------------------------------------------------
# Spaltenzuordnung je Kategorie (SMARD-Name ohne Einheit -> interner Name)
# --------------------------------------------------------------------------
TIME_COLUMNS = {"Datum von": "start", "Datum bis": "end"}

GENERATION_COLUMNS = {
    "Biomasse": "biomass",
    "Wasserkraft": "hydro",
    "Wind Offshore": "wind_offshore",
    "Wind Onshore": "wind_onshore",
    "Photovoltaik": "solar",
    "Sonstige Erneuerbare": "other_renewable",
    "Kernenergie": "nuclear",
    "Braunkohle": "lignite",
    "Steinkohle": "hard_coal",
    "Erdgas": "natural_gas",
    "Pumpspeicher": "pumped_storage",
    "Sonstige Konventionelle": "other_conventional",
}

CONSUMPTION_COLUMNS = {
    "Netzlast": "load",
    "Residuallast": "residual_load",
}

PRICE_COLUMNS = {
    "Deutschland/Luxemburg": "price_de_lu",
    # Bis 30.09.2018 gemeinsames Marktgebiet mit Österreich
    "Deutschland/Österreich/Luxemburg": "price_de_at_lu",
}

COLUMN_MAPS = {
    "generation": GENERATION_COLUMNS,
    "consumption": CONSUMPTION_COLUMNS,
    "price": PRICE_COLUMNS,
}

CATEGORY_LABELS = {
    "generation": "Realisierte Erzeugung",
    "consumption": "Realisierter Stromverbrauch",
    "price": "Großhandelspreise",
}

# --------------------------------------------------------------------------
# Energieträger
# --------------------------------------------------------------------------
RENEWABLE_SOURCES = (
    "wind_onshore",
    "wind_offshore",
    "solar",
    "biomass",
    "hydro",
    "other_renewable",
)
CONVENTIONAL_SOURCES = (
    "nuclear",
    "lignite",
    "hard_coal",
    "natural_gas",
    "pumped_storage",
    "other_conventional",
)
ENERGY_SOURCES = RENEWABLE_SOURCES + CONVENTIONAL_SOURCES

# Deutsche Anzeigenamen für GUI, Tabellen und Diagramme
LABELS = {
    "wind_onshore": "Wind Onshore",
    "wind_offshore": "Wind Offshore",
    "solar": "Photovoltaik",
    "biomass": "Biomasse",
    "hydro": "Wasserkraft",
    "other_renewable": "Sonstige Erneuerbare",
    "nuclear": "Kernenergie",
    "lignite": "Braunkohle",
    "hard_coal": "Steinkohle",
    "natural_gas": "Erdgas",
    "pumped_storage": "Pumpspeicher",
    "other_conventional": "Sonstige Konventionelle",
    "load": "Netzlast",
    "residual_load": "Residuallast",
    "price_de_lu": "Day-Ahead-Preis DE/LU",
    "renewable_total": "Erneuerbare gesamt",
    "generation_total": "Erzeugung gesamt",
    "renewable_share": "EE-Anteil",
}

UNITS = {
    "price_de_lu": "€/MWh",
    "renewable_share": "%",
}
DEFAULT_UNIT = "MWh"

# Feste Farbe je Energieträger, in allen Diagrammen identisch
COLORS = {
    "wind_onshore": "#1f77b4",
    "wind_offshore": "#6baed6",
    "solar": "#f2c318",
    "biomass": "#2ca02c",
    "hydro": "#17becf",
    "other_renewable": "#98df8a",
    "nuclear": "#9467bd",
    "lignite": "#8c564b",
    "hard_coal": "#3b3b3b",
    "natural_gas": "#ff7f0e",
    "pumped_storage": "#7f7f7f",
    "other_conventional": "#c7c7c7",
    "renewable_share": "#2ca02c",
    "price_de_lu": "#d62728",
}

# Gruppen für die laienfreundliche Web-Oberfläche. Reihenfolge und Farben
# sind mit dem Farbprüfskript auf Farbfehlsichtigkeit geprüft (benachbarte
# Flächen im gestapelten Diagramm bleiben unterscheidbar).
SOURCE_GROUPS = {
    "Wind": ("wind_onshore", "wind_offshore"),
    "Sonne": ("solar",),
    "Biomasse & Wasser": ("biomass", "hydro", "other_renewable"),
    "Kernenergie": ("nuclear",),
    "Kohle": ("lignite", "hard_coal"),
    "Erdgas & Sonstige": (
        "natural_gas", "pumped_storage", "other_conventional"
    ),
}
RENEWABLE_GROUPS = ("Wind", "Sonne", "Biomasse & Wasser")
GROUP_COLORS = {
    "Wind": "#257de0",
    "Sonne": "#f2a600",
    "Biomasse & Wasser": "#008a17",
    "Kernenergie": "#ee7fac",
    "Kohle": "#6a4ce2",
    "Erdgas & Sonstige": "#f47230",
}

# --------------------------------------------------------------------------
# Analyse
# --------------------------------------------------------------------------
RESOLUTIONS = {
    "Viertelstunde": "15min",
    "Stunde": "1h",
    "Tag": "1D",
    "Monat": "1MS",
    "Jahr": "1YS",
}
DEFAULT_RESOLUTION = "Tag"
DEFAULT_PRICE_THRESHOLD = 0.0      # €/MWh, "negativer Preis"
FORECAST_TARGET_YEAR = 2030
MIN_YEARS_FOR_TREND = 3
# Ein Jahr gilt als vollständig, wenn mindestens dieser Anteil der
# Viertelstunden vorhanden ist (wichtig für die Regression).
MIN_YEAR_COVERAGE = 0.95
SUMMER_MONTHS = (6, 7, 8)
WINTER_MONTHS = (12, 1, 2)

# --------------------------------------------------------------------------
# Quellen- und Lizenzhinweis
# --------------------------------------------------------------------------
# Abrufdatum der manuell heruntergeladenen Team-Daten. Wurden die Daten
# automatisch von SMARD geholt, gilt das Datum aus data/smard_live/
# stand.json (siehe data_retrieved()).
MANUAL_DATA_RETRIEVED = "05.12.2026"


def data_retrieved() -> str:
    """Abrufdatum für den Quellenhinweis (``TT.MM.JJJJ``).

    Wird bei jedem Aufruf neu gelesen, damit nach einer Aktualisierung in
    der laufenden App sofort das neue Datum erscheint.
    """
    try:
        with open(SMARD_LIVE_DIR / "stand.json", encoding="utf-8") as handle:
            updated = datetime.fromisoformat(json.load(handle)["updated"])
    except (OSError, ValueError, KeyError):
        return MANUAL_DATA_RETRIEVED
    return updated.astimezone(ZoneInfo(LOCAL_TIMEZONE)).strftime("%d.%m.%Y")


def source_note() -> str:
    """Quellen- und Lizenzhinweis mit aktuellem Abrufdatum."""
    return ("Daten: Bundesnetzagentur | SMARD.de, Lizenz CC BY 4.0, "
            f"abgerufen am {data_retrieved()}")


# Stand beim Programmstart (für Desktop-App und Export)
DATA_RETRIEVED = data_retrieved()
SOURCE_NOTE = source_note()
APP_NAME = "EnergieWende-Analyzer"
