"""Daten laden, zwischenspeichern und Filter der Web-Oberfläche.

Streamlit führt das Skript bei jeder Interaktion neu aus. Damit die
über 400.000 Zeilen nicht jedes Mal neu eingelesen werden, speichern
``st.cache_resource`` und ``st.cache_data`` Daten und Ergebnisse
zwischen. Der Schlüssel enthält Pfad, Größe und Änderungszeit jeder
Datei, sodass geänderte Dateien automatisch neu geladen werden.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from energiewende import config
from energiewende.analysis.forecast import run_forecast, yearly_share
from energiewende.analysis.statistics import (
    negative_price_stats,
    price_by_year,
)
from energiewende.data.exceptions import AnalyzerError
from energiewende.data.filters import select_period
from energiewende.data.loader import find_csv_files, load_files
from energiewende.data.models import AnalysisResult, DatasetInfo

UPLOAD_DIR = Path(tempfile.gettempdir()) / "energiewende_uploads"
FileKey = tuple[tuple[str, int, float], ...]


@dataclass(frozen=True)
class Context:
    """Alles, was eine Seite zum Darstellen braucht.

    Attributes:
        key: Cache-Schlüssel des Datenbestands.
        source: Beschreibung der Datenquelle für die Anzeige.
        demo: ``True``, wenn nur die künstlichen Beispieldaten geladen sind.
        start: Erster Tag des gewählten Zeitraums.
        end: Letzter Tag des gewählten Zeitraums.
        first: Erster Tag mit Daten überhaupt.
        last: Letzter Tag mit Daten überhaupt.
        threshold: Preis-Schwellwert in €/MWh.
    """

    key: FileKey
    source: str
    demo: bool
    start: date
    end: date
    first: date
    last: date
    threshold: float


def file_key(paths: list[Path]) -> FileKey:
    """Cache-Schlüssel aus Pfad, Größe und Änderungszeit der Dateien."""
    return tuple(
        (str(path), path.stat().st_size, path.stat().st_mtime)
        for path in sorted(paths)
    )


def save_uploads(uploads: list) -> list[Path]:
    """Speichert hochgeladene Dateien in einem temporären Ordner."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for upload in uploads:
        path = UPLOAD_DIR / Path(upload.name).name
        with open(path, "wb") as handle:
            handle.write(upload.getbuffer())
        paths.append(path)
    return paths


def default_files() -> tuple[list[Path], str, bool]:
    """Sucht SMARD-Dateien im Datenordner, sonst die Beispieldaten.

    Returns:
        Tupel aus Dateien, Beschreibung und Demo-Kennzeichen.
    """
    for directory in config.DATA_DIRS:
        files = find_csv_files(directory) if directory.is_dir() else []
        if files:
            name = ("SMARD.de (live)" if directory == config.SMARD_LIVE_DIR
                    else f"Ordner „{directory.name}“")
            return files, name, False
    return list(config.DEMO_FILES), "Beispieldaten", True


@st.cache_resource(show_spinner="Strommarktdaten werden geladen …",
                   max_entries=2)
def load_dataset(key: FileKey) -> tuple[pd.DataFrame, DatasetInfo]:
    """Lädt die Dateien einmal und hält sie im Speicher."""
    return load_files([Path(path) for path, _, _ in key])


@st.cache_resource(show_spinner=False, max_entries=10)
def period_data(key: FileKey, start: date, end: date) -> pd.DataFrame:
    """Daten des gewählten Zeitraums (Originalauflösung)."""
    data, _ = load_dataset(key)
    return select_period(data, start, end)


@st.cache_data(show_spinner="Berechne Kennzahlen …")
def yearly_overview(key: FileKey, start: date, end: date,
                    threshold: float) -> pd.DataFrame:
    """Kennzahlen je Jahr für die Startseite.

    Spalten: ``share`` (Ökostrom-Anteil, nur vollständige Jahre),
    ``negative_hours`` und ``price`` (Ø Börsenpreis).
    """
    data = period_data(key, start, end)
    parts = {"share": _safe(lambda: yearly_share(data))}
    prices = _safe(lambda: negative_price_stats(data, threshold).table)
    if prices is not None:
        parts["negative_hours"] = prices.iloc[:, 0]
        parts["price"] = _safe(lambda: price_by_year(data))
    frame = pd.DataFrame({k: v for k, v in parts.items() if v is not None})
    frame.index.name = "Jahr"
    return frame


@st.cache_data(show_spinner="Berechne Trend …")
def forecast_result(key: FileKey, start: date, end: date,
                    start_year: int | None) -> AnalysisResult | str:
    """Trendfortschreibung oder die Fehlermeldung als Text."""
    try:
        return run_forecast(period_data(key, start, end), start_year)
    except AnalyzerError as err:
        return str(err)


@dataclass(frozen=True)
class PartialYear:
    """Vergleichswerte, wenn das letzte Jahr noch nicht vorbei ist.

    Ein laufendes Jahr (z. B. 2026 bis 09.12.) mit dem ganzen Vorjahr zu
    vergleichen, würde einen Rückgang vortäuschen. Verglichen wird daher
    mit demselben Zeitraum des Vorjahres (01.01. bis zum gleichen Tag).

    Attributes:
        until: Letzter Tag mit Preisdaten im laufenden Jahr.
        negative_hours: Stunden unter der Schwelle im Vorjahreszeitraum.
        price: Ø Preis im Vorjahreszeitraum (€/MWh).
    """

    until: date
    negative_hours: float | None
    price: float | None


@st.cache_data(show_spinner=False)
def partial_year(key: FileKey, start: date, end: date,
                 threshold: float) -> PartialYear | None:
    """Vorjahresvergleich für ein unvollständiges letztes Jahr.

    Returns:
        ``None``, wenn das letzte Jahr mit Preisdaten vollständig ist.
    """
    data = period_data(key, start, end)
    if "price_de_lu" not in data:
        return None
    prices = data["price_de_lu"].dropna()
    if prices.empty:
        return None
    until = prices.index[-1].tz_convert(config.LOCAL_TIMEZONE).date()
    if (until.month, until.day) == (12, 31):
        return None
    day = min(until.day, 28) if until.month == 2 else until.day
    full, _ = load_dataset(key)
    try:
        previous = select_period(full, date(until.year - 1, 1, 1),
                                 date(until.year - 1, until.month, day))
    except AnalyzerError:
        return PartialYear(until, None, None)
    hours = _safe(lambda: negative_price_stats(previous, threshold).table)
    price = _safe(lambda: price_by_year(previous))
    return PartialYear(
        until,
        float(hours.iloc[0, 0]) if hours is not None else None,
        float(price.iloc[0]) if price is not None and len(price) else None,
    )


def _safe(function):
    """Führt eine Analyse aus und gibt bei fachlichen Fehlern None zurück.

    Fehlende Kategorien (z. B. keine Preisdatei geladen) sollen nicht die
    ganze Seite verhindern, sondern nur die betroffene Kachel.
    """
    try:
        return function()
    except AnalyzerError:
        return None


def current() -> Context:
    """Kontext der aktuellen Sitzung (wird in der Seitenleiste gesetzt)."""
    return st.session_state["context"]
