"""Dateityp, Zeitraum und Spaltennamen von SMARD-CSVs erkennen.

Pflichtkonstrukt **Regex**: Aus Dateinamen wie
``Realisierte_Erzeugung_201501010000_202002010000_Viertelstunde.csv``
werden Kategorie, Zeitraum und Auflösung gelesen, und lange Spaltennamen
wie ``Photovoltaik [MWh] Originalauflösungen`` werden gekürzt.

Verantwortlich: Rolle 1 (Daten)
"""

import logging
import re
from datetime import datetime
from pathlib import Path

from energiewende import config
from energiewende.data.exceptions import InvalidFormatError
from energiewende.data.models import FileInfo

logger = logging.getLogger(__name__)

# "Gro.{1,2}handelspreise" passt auf "Großhandelspreise" und "Gro_handels..."
_CATEGORY_PATTERNS = {
    "generation": r"Realisierte[_ ]Erzeugung",
    "consumption": r"Realisierter[_ ]Stromverbrauch",
    "price": r"Gro.{1,2}handelspreise",
}
FILENAME_PATTERN = re.compile(
    r"_(?P<start>\d{12})_(?P<end>\d{12})"
    r"_(?P<resolution>Viertelstunde|Stunde|Tag|Woche|Monat|Jahr)",
    re.IGNORECASE)
_UNIT_PATTERN = re.compile(r"\s*\[[^\]]*\]")  # z. B. " [MWh]"
_SUFFIX_PATTERN = re.compile(
    r"\s*(Original|Berechnete)\s*auflösung(en)?\s*$", re.IGNORECASE)
# Merkmalsspalten, falls die Datei umbenannt wurde
_HEADER_HINTS = {"generation": "Photovoltaik", "consumption": "Netzlast",
                 "price": "Deutschland/Luxemburg"}


def clean_column_name(name: str) -> str:
    """``"Photovoltaik [MWh] Originalauflösungen"`` -> ``"Photovoltaik"``."""
    return _SUFFIX_PATTERN.sub("", _UNIT_PATTERN.sub("", name)).strip()


def detect_category_from_header(columns: list[str]) -> str | None:
    """Erkennt die Kategorie an typischen Spaltennamen, sonst ``None``."""
    cleaned = {clean_column_name(column) for column in columns}
    return next((category for category, hint in _HEADER_HINTS.items()
                 if hint in cleaned), None)


def detect_file_type(path: Path, columns: list[str] | None = None) -> FileInfo:
    """Erkennt Kategorie, Zeitraum und Auflösung aus Dateiname/Kopfzeile."""
    path = Path(path)
    category = next((key for key, pattern in _CATEGORY_PATTERNS.items()
                     if re.search(pattern, path.name, re.IGNORECASE)), None)
    if category is None and columns is not None:
        category = detect_category_from_header(columns)
    if category is None:
        raise InvalidFormatError(
            f"Dateityp von „{path.name}“ nicht erkannt. Bitte CSV aus dem "
            "SMARD-Downloadcenter verwenden (Realisierte Erzeugung, "
            "Realisierter Stromverbrauch oder Großhandelspreise).")
    match = FILENAME_PATTERN.search(path.name)
    if match is None:
        logger.info("Kein Zeitraum im Dateinamen von %s", path.name)
        return FileInfo(path=path, category=category)
    return FileInfo(
        path=path, category=category,
        start=datetime.strptime(match["start"], "%Y%m%d%H%M"),
        end=datetime.strptime(match["end"], "%Y%m%d%H%M"),
        resolution=match["resolution"].capitalize())


def normalize_columns(columns: list[str], category: str) -> dict[str, str]:
    """Ordnet SMARD-Spalten den internen Namen zu; unbekannte entfallen."""
    mapping = {**config.TIME_COLUMNS, **config.COLUMN_MAPS[category]}
    renamed = {column: mapping[clean_column_name(column)]
               for column in columns if clean_column_name(column) in mapping}
    found = set(renamed.values())
    if not {"start", "end"} <= found:
        raise InvalidFormatError(
            "Spalten „Datum von“/„Datum bis“ fehlen. Ist das Trennzeichen "
            "ein Semikolon? Bitte CSV aus dem SMARD-Downloadcenter "
            "verwenden.")
    if len(found) == 2:
        raise InvalidFormatError(
            "Keine bekannten Messspalten für die Kategorie "
            f"„{config.CATEGORY_LABELS[category]}“ gefunden.")
    return renamed
