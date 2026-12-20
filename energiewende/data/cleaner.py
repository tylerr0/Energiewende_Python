"""Bereinigung der Rohdaten: Zahlenformat, fehlende Werte, Zeitzone.

Verantwortlich: Rolle 1 (Daten)
"""

import logging

import numpy as np
import pandas as pd

from energiewende import config
from energiewende.data.exceptions import InvalidFormatError

logger = logging.getLogger(__name__)


def to_numeric(values: pd.Series) -> tuple[pd.Series, int]:
    """Wandelt eine Spalte im deutschen Zahlenformat in ``float`` um."""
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

    Im Oktober kommt die Stunde ab 02:00 doppelt vor: zuerst Sommerzeit,
    dann Winterzeit. ``ambiguous="infer"`` scheitert an Dateigrenzen.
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
    """Bereinigt eine bereits umbenannte Rohtabelle einer Kategorie."""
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

    Bis 30.09.2018 gab es nur den gemeinsamen Preis für DE/AT/LU.
    """
    if "price_de_at_lu" not in data.columns:
        return data
    if "price_de_lu" not in data.columns:
        data["price_de_lu"] = np.nan
    data["price_de_lu"] = data["price_de_lu"].fillna(data["price_de_at_lu"])
    return data.drop(columns="price_de_at_lu")


def add_derived_columns(data: pd.DataFrame) -> pd.DataFrame:
    """Ergänzt Summe Erneuerbare, Gesamterzeugung und EE-Anteil."""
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
