"""Dateityp, Zeitraum und Spaltennamen von SMARD-CSVs erkennen.

Hier steckt das Pflichtkonstrukt **Regex**: Aus Dateinamen wie
``Realisierte_Erzeugung_201501010000_202002010000_Viertelstunde.csv``
werden Kategorie, Zeitraum und Auflösung gelesen, und lange Spaltennamen
wie ``Photovoltaik [MWh] Originalauflösungen`` werden auf kurze interne
Namen wie ``solar`` gebracht.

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

# Kategorie am Anfang des Dateinamens. "Gro.?handelspreise" deckt sowohl
# "Großhandelspreise" als auch den SMARD-Export "Gro_handelspreise" ab.
_CATEGORY_PATTERNS = {
    "generation": r"Realisierte[_ ]Erzeugung",
    "consumption": r"Realisierter[_ ]Stromverbrauch",
    "price": r"Gro.{1,2}handelspreise",
}

# Zeitraum und Auflösung: zwei 12-stellige Zeitstempel (JJJJMMTTHHMM)
# und danach die Auflösung, z. B. "_201501010000_202002010000_Stunde".
FILENAME_PATTERN = re.compile(
    r"_(?P<start>\d{12})_(?P<end>\d{12})"
    r"_(?P<resolution>Viertelstunde|Stunde|Tag|Woche|Monat|Jahr)",
    re.IGNORECASE,
)

# Einheit in eckigen Klammern, z. B. " [MWh]" oder " [€/MWh]"
_UNIT_PATTERN = re.compile(r"\s*\[[^\]]*\]")
# Zusatz am Ende, z. B. " Originalauflösungen" oder
# " Berechnete Auflösungen"
_SUFFIX_PATTERN = re.compile(
    r"\s*(Original|Berechnete)\s*auflösung(en)?\s*$", re.IGNORECASE
)

# Merkmalsspalten, an denen die Kategorie im Notfall erkannt wird
_HEADER_HINTS = {
    "generation": "Photovoltaik",
    "consumption": "Netzlast",
    "price": "Deutschland/Luxemburg",
}


def _parse_timestamp(text: str) -> datetime:
    """Wandelt ``JJJJMMTTHHMM`` aus dem Dateinamen in ``datetime`` um."""
    return datetime.strptime(text, "%Y%m%d%H%M")


def clean_column_name(name: str) -> str:
    """Entfernt Einheit und Auflösungs-Zusatz aus einem SMARD-Spaltennamen.

    Args:
        name: Originaler Spaltenname, z. B.
            ``"Photovoltaik [MWh] Originalauflösungen"``.

    Returns:
        Bereinigter Name, z. B. ``"Photovoltaik"``.
    """
    without_unit = _UNIT_PATTERN.sub("", name)
    return _SUFFIX_PATTERN.sub("", without_unit).strip()


def detect_category_from_header(columns: list[str]) -> str | None:
    """Erkennt die Kategorie anhand typischer Spaltennamen.

    Args:
        columns: Spaltennamen der Kopfzeile.

    Returns:
        Kategorie oder ``None``, wenn keine passende Spalte vorkommt.
    """
    cleaned = {clean_column_name(column) for column in columns}
    matches = [
        category
        for category, hint in _HEADER_HINTS.items()
        if hint in cleaned
    ]
    return matches[0] if matches else None


def detect_file_type(
    path: Path, columns: list[str] | None = None
) -> FileInfo:
    """Erkennt Kategorie, Zeitraum und Auflösung einer SMARD-Datei.

    Zuerst wird der Dateiname per Regex ausgewertet. Ist die Kategorie dort
    nicht erkennbar (z. B. weil die Datei umbenannt wurde), entscheidet die
    Kopfzeile.

    Args:
        path: Pfad zur CSV-Datei.
        columns: Optional die Spaltennamen der Kopfzeile.

    Returns:
        Erkannte Dateiinformationen.

    Raises:
        InvalidFormatError: Weder Dateiname noch Kopfzeile passen zu einer
            bekannten SMARD-Kategorie.
    """
    name = Path(path).name
    category = next(
        (
            key
            for key, pattern in _CATEGORY_PATTERNS.items()
            if re.search(pattern, name, re.IGNORECASE)
        ),
        None,
    )
    if category is None and columns is not None:
        category = detect_category_from_header(columns)
    if category is None:
        raise InvalidFormatError(
            f"Dateityp von „{name}“ nicht erkannt. Bitte CSV aus dem "
            "SMARD-Downloadcenter verwenden (Realisierte Erzeugung, "
            "Realisierter Stromverbrauch oder Großhandelspreise)."
        )

    match = FILENAME_PATTERN.search(name)
    if match is None:
        logger.info("Kein Zeitraum im Dateinamen von %s gefunden", name)
        return FileInfo(path=Path(path), category=category)
    return FileInfo(
        path=Path(path),
        category=category,
        start=_parse_timestamp(match["start"]),
        end=_parse_timestamp(match["end"]),
        resolution=match["resolution"].capitalize(),
    )


def normalize_columns(columns: list[str], category: str) -> dict[str, str]:
    """Ordnet SMARD-Spaltennamen den internen snake_case-Namen zu.

    Spalten, die das Projekt nicht braucht (z. B. Preise der Nachbarländer),
    tauchen im Ergebnis nicht auf und werden später verworfen.

    Args:
        columns: Originale Spaltennamen der Kopfzeile.
        category: Erkannte Kategorie der Datei.

    Returns:
        Zuordnung ``{originaler Name: interner Name}``.

    Raises:
        InvalidFormatError: Zeitspalten oder alle Messspalten fehlen. Das
            passiert typischerweise bei falschem Trennzeichen.
    """
    mapping = {**config.TIME_COLUMNS, **config.COLUMN_MAPS[category]}
    renamed = {
        column: mapping[clean_column_name(column)]
        for column in columns
        if clean_column_name(column) in mapping
    }
    found = set(renamed.values())
    if not {"start", "end"} <= found:
        raise InvalidFormatError(
            "Spalten „Datum von“/„Datum bis“ fehlen. Ist das Trennzeichen "
            "ein Semikolon? Bitte CSV aus dem SMARD-Downloadcenter "
            "verwenden."
        )
    if len(found) == 2:
        raise InvalidFormatError(
            "Keine bekannten Messspalten für die Kategorie "
            f"„{config.CATEGORY_LABELS[category]}“ gefunden."
        )
    return renamed
