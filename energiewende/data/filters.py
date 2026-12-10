"""Filtereingaben prüfen und auf den Datenbestand anwenden.

Die GUI liefert nur Texte aus Eingabefeldern. Hier werden sie geprüft
(Regex für das Datumsformat), in ein ``FilterSettings``-Objekt übersetzt
und auf den zentralen DataFrame angewendet.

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

# Spalten, die beim Vergröbern gemittelt statt summiert werden
_MEAN_COLUMNS = ("price_de_lu",)
_DERIVED_COLUMNS = ("renewable_total", "generation_total", "renewable_share")


def parse_date_input(text: str, field: str) -> date:
    """Prüft eine Datumseingabe im Format ``TT.MM.JJJJ``.

    Args:
        text: Eingabe aus dem Textfeld.
        field: Name des Felds für die Fehlermarkierung in der GUI.

    Returns:
        Das Datum.

    Raises:
        InvalidInputError: Format falsch oder Datum existiert nicht.
    """
    match = DATE_INPUT_PATTERN.match(text)
    if match is None:
        raise InvalidInputError(
            f"„{text}“ ist kein Datum im Format TT.MM.JJJJ.", field
        )
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError as err:
        raise InvalidInputError(
            f"„{text}“ ist kein gültiges Datum.", field
        ) from err


def parse_threshold(text: str, field: str = "threshold") -> float | None:
    """Prüft den Preis-Schwellwert (deutsches oder englisches Komma).

    Args:
        text: Eingabe aus dem Textfeld, leer bedeutet „kein Schwellwert“.
        field: Name des Felds für die Fehlermarkierung in der GUI.

    Returns:
        Schwellwert in €/MWh oder ``None``.

    Raises:
        InvalidInputError: Eingabe ist keine Zahl.
    """
    if not text.strip():
        return None
    try:
        return float(text.strip().replace(",", "."))
    except ValueError as err:
        raise InvalidInputError(
            f"„{text}“ ist keine Zahl (Beispiel: 0 oder -50,5).", field
        ) from err


def build_filter_settings(
    start_text: str,
    end_text: str,
    sources: tuple[str, ...],
    resolution_label: str = config.DEFAULT_RESOLUTION,
    threshold_text: str = "",
) -> FilterSettings:
    """Erstellt geprüfte Filtereinstellungen aus den GUI-Eingaben.

    Raises:
        InvalidInputError: Datum ungültig, Von nach Bis, Schwellwert keine
            Zahl, unbekannte Auflösung oder kein Energieträger gewählt.
    """
    start = parse_date_input(start_text, "start")
    end = parse_date_input(end_text, "end")
    if start > end:
        raise InvalidInputError(
            "Das Von-Datum liegt nach dem Bis-Datum.", "end"
        )
    if resolution_label not in config.RESOLUTIONS:
        raise InvalidInputError(
            f"Unbekannte Auflösung „{resolution_label}“.", "resolution"
        )
    if not sources:
        raise InvalidInputError(
            "Bitte mindestens einen Energieträger auswählen.", "sources"
        )
    return FilterSettings(
        start=start,
        end=end,
        sources=tuple(sources),
        resolution=config.RESOLUTIONS[resolution_label],
        price_threshold=parse_threshold(threshold_text),
    )


def select_period(data: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Schneidet den Zeitraum ``start`` bis ``end`` (je einschließlich) aus.

    Die Tage sind in deutscher Ortszeit gemeint und werden in UTC-Grenzen
    umgerechnet.

    Raises:
        EmptySelectionError: Im Zeitraum liegen keine Daten.
    """
    lower = pd.Timestamp(start, tz=config.LOCAL_TIMEZONE).tz_convert("UTC")
    # Kalendertag addieren (nicht 24 h), damit Tage mit Zeitumstellung
    # vollständig erfasst werden
    upper = pd.Timestamp(
        end + timedelta(days=1), tz=config.LOCAL_TIMEZONE
    ).tz_convert("UTC")
    selected = data[(data.index >= lower) & (data.index < upper)]
    if selected.empty:
        raise EmptySelectionError(
            f"Zwischen {start:%d.%m.%Y} und {end:%d.%m.%Y} liegen keine "
            "Daten. Bitte Zeitraum anpassen oder weitere Dateien laden."
        )
    return selected


def resample(data: pd.DataFrame, frequency: str) -> pd.DataFrame:
    """Vergröbert die Zeitreihe auf eine andere Auflösung.

    Energiemengen (MWh) werden summiert, Preise gemittelt und der EE-Anteil
    aus den Summen neu berechnet (ein Mittelwert der Anteile wäre falsch
    gewichtet). Gerechnet wird in deutscher Ortszeit, damit ein „Tag“ von
    0 bis 24 Uhr reicht.

    Args:
        data: Zentraler DataFrame mit UTC-Index.
        frequency: Pandas-Frequenz, z. B. ``"1h"`` oder ``"1MS"``.

    Returns:
        Vergröberter DataFrame mit UTC-Index.
    """
    if frequency == "15min":
        return data
    base = data.drop(columns=[c for c in _DERIVED_COLUMNS
                              if c in data.columns])
    local = base.tz_convert(config.LOCAL_TIMEZONE)
    mean_columns = [c for c in base.columns if c in _MEAN_COLUMNS]
    sum_columns = [c for c in base.columns if c not in _MEAN_COLUMNS]
    resampler = local.resample(frequency)
    parts = []
    if sum_columns:
        parts.append(resampler[sum_columns].sum(min_count=1))
    if mean_columns:
        parts.append(resampler[mean_columns].mean())
    resampled = pd.concat(parts, axis=1)[list(base.columns)]
    resampled = resampled.dropna(how="all").tz_convert("UTC")
    return add_derived_columns(resampled)


def apply_filter(data: pd.DataFrame, settings: FilterSettings) -> pd.DataFrame:
    """Wendet alle Filtereinstellungen auf den Datenbestand an.

    Die Spalten bleiben vollständig erhalten, weil der EE-Anteil alle
    Energieträger braucht. Welche Träger angezeigt werden, entscheidet die
    GUI anhand von ``settings.sources``.

    Raises:
        EmptySelectionError: Nach dem Filtern bleiben keine Zeilen übrig.
    """
    selected = select_period(data, settings.start, settings.end)
    result = resample(selected, settings.resolution)
    if settings.min_renewable_share is not None:
        result = result[
            result["renewable_share"] >= settings.min_renewable_share
        ]
    if result.empty:
        raise EmptySelectionError(
            "Mit diesen Filtereinstellungen bleiben keine Daten übrig."
        )
    return result
