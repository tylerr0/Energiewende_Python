"""Bereinigung der Rohdaten: Zahlenformat, fehlende Werte, Zeitzone.

SMARD liefert Zahlen im deutschen Format (``1.234,56``), fehlende Werte
als ``-`` und Zeitstempel in deutscher Ortszeit. Durch die Zeitumstellung
fehlt im März eine Stunde und im Oktober kommt eine Stunde doppelt vor.
Dieses Modul macht daraus einen sauberen DataFrame mit eindeutigem
UTC-Zeitindex und rein numerischen Spalten.

Verantwortlich: Rolle 1 (Daten)
"""

import logging

import numpy as np
import pandas as pd

from energiewende import config
from energiewende.data.exceptions import InvalidFormatError

logger = logging.getLogger(__name__)


def to_numeric(values: pd.Series) -> tuple[pd.Series, int]:
    """Wandelt eine Spalte im deutschen Zahlenformat in ``float`` um.

    Args:
        values: Spalte mit Texten wie ``"1.234,56"``, ``"-12,5"`` oder
            ``"-"``.

    Returns:
        Tupel aus der numerischen Spalte und der Anzahl fehlender Werte.
    """
    text = values.astype(str).str.strip()
    missing = text.isin([config.MISSING_VALUE, ""])
    normalized = (
        text.mask(missing)
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    numbers = pd.to_numeric(normalized, errors="coerce")
    unreadable = int(numbers.isna().sum() - missing.sum())
    if unreadable:
        logger.warning(
            "%d Werte in Spalte %s waren keine Zahl und wurden zu NaN",
            unreadable,
            values.name,
        )
    return numbers.astype("float64"), int(missing.sum())


def localize_timestamps(values: pd.Series) -> pd.DatetimeIndex:
    """Wandelt deutsche Ortszeit (``TT.MM.JJJJ HH:MM``) in UTC um.

    Bei der Zeitumstellung im Oktober kommen die Zeiten von 02:00 bis
    02:59 zweimal vor. Das erste Vorkommen ist Sommerzeit, das zweite
    Winterzeit. Statt ``ambiguous="infer"`` wird das direkt aus den
    Duplikaten abgeleitet, weil ``infer`` an Datei- oder Chunk-Grenzen
    scheitern kann. Die im März fehlende Stunde wird mit
    ``nonexistent="shift_forward"`` abgefangen.

    Args:
        values: Spalte „Datum von“ als Text.

    Returns:
        Zeitindex in UTC.

    Raises:
        InvalidFormatError: Ein Datum passt nicht zum Format
            ``TT.MM.JJJJ HH:MM``.
    """
    try:
        naive = pd.to_datetime(values, format=config.DATE_FORMAT)
    except (ValueError, TypeError) as err:
        raise InvalidFormatError(
            "Datum nicht im SMARD-Format TT.MM.JJJJ HH:MM. Wurde die Datei "
            "mit deutscher Spracheinstellung heruntergeladen?"
        ) from err
    is_summer_time = ~naive.duplicated(keep="first").to_numpy()
    local = pd.DatetimeIndex(naive).tz_localize(
        config.LOCAL_TIMEZONE,
        ambiguous=is_summer_time,
        nonexistent="shift_forward",
    )
    return local.tz_convert("UTC")


def clean(raw: pd.DataFrame, category: str) -> tuple[pd.DataFrame, int]:
    """Bereinigt eine bereits umbenannte Rohtabelle einer Kategorie.

    Args:
        raw: DataFrame mit den Spalten ``start``, ``end`` und den
            Messspalten als Text.
        category: Kategorie der Datei (``"generation"``, ...).

    Returns:
        Tupel aus dem bereinigten DataFrame (UTC-Index ``timestamp``,
        numerische Spalten, sortiert, ohne Duplikate) und der Anzahl
        fehlender Werte.

    Raises:
        InvalidFormatError: Zeitstempel sind nicht lesbar.
    """
    value_columns = [c for c in raw.columns if c not in ("start", "end")]
    converted = [to_numeric(raw[column]) for column in value_columns]
    missing_total = sum(missing for _, missing in converted)
    if missing_total:
        logger.warning(
            "%d fehlende Werte („-“) in %s durch NaN ersetzt",
            missing_total,
            config.CATEGORY_LABELS[category],
        )

    data = pd.DataFrame(
        {column: series.to_numpy() for column, (series, _) in
         zip(value_columns, converted)},
        index=localize_timestamps(raw["start"]),
    )
    data.index.name = "timestamp"

    if category == "price":
        data = _combine_price_zones(data)

    data = data.sort_index()
    duplicates = data.index.duplicated(keep="first")
    if duplicates.any():
        logger.warning("%d doppelte Zeitstempel entfernt", duplicates.sum())
        data = data[~duplicates]
    return data, missing_total


def _combine_price_zones(data: pd.DataFrame) -> pd.DataFrame:
    """Führt die Preise der Marktgebiete DE/AT/LU und DE/LU zusammen.

    Bis 30.09.2018 bildeten Deutschland, Österreich und Luxemburg ein
    gemeinsames Marktgebiet, danach gibt es den Preis für DE/LU. Für eine
    durchgehende Zeitreihe wird der alte Preis dort verwendet, wo der neue
    fehlt.
    """
    if "price_de_at_lu" not in data.columns:
        return data
    if "price_de_lu" not in data.columns:
        data["price_de_lu"] = np.nan
    data["price_de_lu"] = data["price_de_lu"].fillna(data["price_de_at_lu"])
    return data.drop(columns="price_de_at_lu")


def add_derived_columns(data: pd.DataFrame) -> pd.DataFrame:
    """Ergänzt Summe Erneuerbare, Gesamterzeugung und EE-Anteil.

    Der EE-Anteil bezieht sich auf die Erzeugung (nicht auf den Verbrauch)
    und wird in Prozent angegeben. Zeilen ohne Erzeugungsdaten bekommen
    NaN statt 0, damit sie Mittelwerte nicht verfälschen.

    Args:
        data: Bereinigter DataFrame im Wide-Format.

    Returns:
        Kopie des DataFrames mit den Spalten ``renewable_total``,
        ``generation_total`` und ``renewable_share``.
    """
    result = data.copy()
    renewable = [c for c in config.RENEWABLE_SOURCES if c in result.columns]
    all_sources = [c for c in config.ENERGY_SOURCES if c in result.columns]
    if not all_sources:
        return result
    result["renewable_total"] = result[renewable].sum(axis=1, min_count=1)
    result["generation_total"] = result[all_sources].sum(
        axis=1, min_count=1
    )
    total = result["generation_total"].where(result["generation_total"] > 0)
    result["renewable_share"] = result["renewable_total"] / total * 100
    return result
