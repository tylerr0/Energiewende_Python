"""Filtereingaben prüfen (Regex für das Datum) und auf die Daten anwenden.

Verantwortlich: Rolle 1 (Daten)
"""

import re
from datetime import date, timedelta

import pandas as pd

from energiewende import config
from energiewende.data.cleaner import add_derived_columns
from energiewende.data.exceptions import EmptySelectionError, InvalidInputError
from energiewende.data.models import FilterSettings

DATE_INPUT_PATTERN = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*$")
_MEAN_COLUMNS = ("price_de_lu",)  # werden gemittelt statt summiert
_DERIVED_COLUMNS = ("renewable_total", "generation_total", "renewable_share")


def parse_date_input(text: str, field: str) -> date:
    """Prüft eine Eingabe ``TT.MM.JJJJ`` und gibt das Datum zurück."""
    match = DATE_INPUT_PATTERN.match(text)
    if match is None:
        raise InvalidInputError(
            f"„{text}“ ist kein Datum im Format TT.MM.JJJJ.", field)
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError as err:
        raise InvalidInputError(f"„{text}“ ist kein gültiges Datum.",
                                field) from err


def parse_threshold(text: str, field: str = "threshold") -> float | None:
    """Prüft den Preis-Schwellwert; leer bedeutet kein Schwellwert."""
    if not text.strip():
        return None
    try:
        return float(text.strip().replace(",", "."))
    except ValueError as err:
        raise InvalidInputError(
            f"„{text}“ ist keine Zahl (Beispiel: 0 oder -50,5).",
            field) from err


def build_filter_settings(start_text: str, end_text: str,
                          sources: tuple[str, ...],
                          resolution_label: str = config.DEFAULT_RESOLUTION,
                          threshold_text: str = "") -> FilterSettings:
    """Erstellt geprüfte Filtereinstellungen aus den Eingabefeldern."""
    start = parse_date_input(start_text, "start")
    end = parse_date_input(end_text, "end")
    if start > end:
        raise InvalidInputError("Das Von-Datum liegt nach dem Bis-Datum.",
                                "end")
    if resolution_label not in config.RESOLUTIONS:
        raise InvalidInputError(
            f"Unbekannte Auflösung „{resolution_label}“.", "resolution")
    if not sources:
        raise InvalidInputError(
            "Bitte mindestens einen Energieträger auswählen.", "sources")
    return FilterSettings(start=start, end=end, sources=tuple(sources),
                          resolution=config.RESOLUTIONS[resolution_label],
                          price_threshold=parse_threshold(threshold_text))


def select_period(data: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Schneidet die Tage ``start`` bis ``end`` (deutsche Ortszeit) aus."""
    lower = pd.Timestamp(start, tz=config.LOCAL_TIMEZONE).tz_convert("UTC")
    # Kalendertag statt 24 h, damit Tage mit Zeitumstellung vollständig sind
    upper = pd.Timestamp(end + timedelta(days=1),
                         tz=config.LOCAL_TIMEZONE).tz_convert("UTC")
    selected = data[(data.index >= lower) & (data.index < upper)]
    if selected.empty:
        raise EmptySelectionError(
            f"Zwischen {start:%d.%m.%Y} und {end:%d.%m.%Y} liegen keine "
            "Daten. Bitte Zeitraum anpassen oder weitere Dateien laden.")
    return selected


def resample(data: pd.DataFrame, frequency: str) -> pd.DataFrame:
    """Vergröbert die Zeitreihe: Mengen summiert, Preise gemittelt,
    EE-Anteil aus den Summen neu berechnet."""
    if frequency == "15min":
        return data
    base = data.drop(columns=[c for c in _DERIVED_COLUMNS
                              if c in data.columns])
    resampler = base.tz_convert(config.LOCAL_TIMEZONE).resample(frequency)
    mean_columns = [c for c in base.columns if c in _MEAN_COLUMNS]
    sum_columns = [c for c in base.columns if c not in _MEAN_COLUMNS]
    parts = []
    if sum_columns:
        parts.append(resampler[sum_columns].sum(min_count=1))
    if mean_columns:
        parts.append(resampler[mean_columns].mean())
    resampled = pd.concat(parts, axis=1)[list(base.columns)]
    return add_derived_columns(resampled.dropna(how="all").tz_convert("UTC"))


def apply_filter(data: pd.DataFrame, settings: FilterSettings) -> pd.DataFrame:
    """Wendet Zeitraum, Auflösung und Mindest-EE-Anteil an."""
    result = resample(select_period(data, settings.start, settings.end),
                      settings.resolution)
    if settings.min_renewable_share is not None:
        result = result[result["renewable_share"]
                        >= settings.min_renewable_share]
    if result.empty:
        raise EmptySelectionError(
            "Mit diesen Filtereinstellungen bleiben keine Daten übrig.")
    return result
