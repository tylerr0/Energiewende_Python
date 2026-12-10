"""SMARD-CSV-Dateien chunkweise einlesen und zusammenführen.

Hier steckt das Pflichtkonstrukt **Generator**: ``iter_chunks()`` liest
eine Datei nicht auf einmal, sondern liefert sie stückweise mit ``yield``
aus. So kann die GUI nach jedem Chunk den Fortschrittsbalken bewegen, und
der Speicherbedarf bleibt auch bei über 400.000 Zeilen je Datei klein.

Verantwortlich: Rolle 1 (Daten)
"""

import logging
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import pandas as pd

from energiewende import config
from energiewende.data.cleaner import add_derived_columns, clean
from energiewende.data.exceptions import DataImportError, InvalidFormatError
from energiewende.data.models import DatasetInfo, FileInfo
from energiewende.data.parser import detect_file_type, normalize_columns

logger = logging.getLogger(__name__)

# Rückmeldung an die GUI: Fortschritt 0..1 und ein kurzer Statustext
ProgressCallback = Callable[[float, str], None]

_READ_ERRORS = (OSError, UnicodeDecodeError)


def read_header(path: Path) -> list[str]:
    """Liest nur die Kopfzeile einer CSV-Datei.

    Args:
        path: Pfad zur Datei.

    Returns:
        Liste der Spaltennamen.

    Raises:
        DataImportError: Datei fehlt, ist nicht lesbar oder leer.
    """
    try:
        with open(path, encoding=config.CSV_SETTINGS["encoding"]) as handle:
            first_line = handle.readline()
    except _READ_ERRORS as err:
        raise DataImportError(
            f"„{Path(path).name}“ kann nicht gelesen werden: {err}"
        ) from err
    if not first_line.strip():
        raise DataImportError(f"„{Path(path).name}“ ist leer.")
    return [name.strip() for name in first_line.rstrip("\r\n").split(";")]


def count_rows(path: Path) -> int:
    """Zählt die Datenzeilen einer Datei (ohne Kopfzeile).

    Wird für einen ehrlichen Fortschrittsbalken gebraucht. Die
    Generator-Expression liest die Datei zeilenweise, ohne sie komplett in
    den Speicher zu laden.
    """
    try:
        with open(path, encoding=config.CSV_SETTINGS["encoding"]) as handle:
            return max(sum(1 for _ in handle) - 1, 0)
    except _READ_ERRORS as err:
        raise DataImportError(
            f"„{Path(path).name}“ kann nicht gelesen werden: {err}"
        ) from err


def iter_chunks(
    path: Path,
    columns: dict[str, str],
    chunksize: int = config.CHUNK_SIZE,
) -> Iterator[pd.DataFrame]:
    """Liefert eine SMARD-CSV stückweise als DataFrames (Generator).

    Args:
        path: Pfad zur CSV-Datei.
        columns: Zuordnung ``{SMARD-Spaltenname: interner Name}``; nur
            diese Spalten werden gelesen.
        chunksize: Zeilen pro Chunk.

    Yields:
        DataFrames mit internen Spaltennamen, Werte noch als Text.

    Raises:
        DataImportError: Datei nicht lesbar.
        InvalidFormatError: Zeilen passen nicht zur Kopfzeile.
    """
    if chunksize <= 0:
        raise ValueError("chunksize muss größer als 0 sein")
    try:
        with open(path, encoding=config.CSV_SETTINGS["encoding"]) as handle:
            reader = pd.read_csv(
                handle,
                sep=config.CSV_SETTINGS["sep"],
                dtype=config.CSV_SETTINGS["dtype"],
                keep_default_na=config.CSV_SETTINGS["keep_default_na"],
                usecols=list(columns),
                chunksize=chunksize,
            )
            for chunk in reader:
                yield chunk.rename(columns=columns)
    except pd.errors.ParserError as err:
        raise InvalidFormatError(
            f"„{Path(path).name}“ hat ein ungültiges CSV-Format: {err}"
        ) from err
    except _READ_ERRORS as err:
        raise DataImportError(
            f"„{Path(path).name}“ kann nicht gelesen werden: {err}"
        ) from err


def inspect_file(path: Path) -> tuple[FileInfo, dict[str, str]]:
    """Erkennt Dateityp und Spaltenzuordnung, ohne Daten zu laden.

    Raises:
        DataImportError: Datei nicht lesbar oder leer.
        InvalidFormatError: Kein SMARD-Format.
    """
    header = read_header(path)
    info = detect_file_type(Path(path), header)
    return info, normalize_columns(header, info.category)


def load_file(
    path: Path,
    chunksize: int = config.CHUNK_SIZE,
    on_chunk: Callable[[int], None] | None = None,
) -> tuple[pd.DataFrame, FileInfo, int]:
    """Lädt und bereinigt eine einzelne SMARD-Datei.

    Args:
        path: Pfad zur CSV-Datei.
        chunksize: Zeilen pro Chunk.
        on_chunk: Wird nach jedem Chunk mit der Zeilenzahl aufgerufen.

    Returns:
        Tupel aus bereinigtem DataFrame, Dateiinformationen und Anzahl
        fehlender Werte.

    Raises:
        DataImportError: Datei nicht lesbar oder ohne Datenzeilen.
        InvalidFormatError: Kein SMARD-Format.
    """
    info, columns = inspect_file(path)
    chunks = []
    for chunk in iter_chunks(path, columns, chunksize):
        chunks.append(chunk)
        if on_chunk is not None:
            on_chunk(len(chunk))
    if not chunks or sum(len(chunk) for chunk in chunks) == 0:
        raise DataImportError(f"„{Path(path).name}“ enthält keine Daten.")
    data, missing = clean(pd.concat(chunks, ignore_index=True),
                          info.category)
    logger.info(
        "%s geladen: %d Zeilen (%s)",
        Path(path).name,
        len(data),
        config.CATEGORY_LABELS[info.category],
    )
    return data, info, missing


def _merge_categories(frames: dict[str, list[pd.DataFrame]]) -> pd.DataFrame:
    """Führt Dateien je Kategorie zusammen und verbindet die Kategorien.

    Überlappende Zeiträume (z. B. derselbe Tag in zwei Jahresdateien)
    werden über doppelte Zeitstempel entfernt.
    """
    per_category = []
    for category_frames in frames.values():
        combined = pd.concat(category_frames).sort_index()
        combined = combined[~combined.index.duplicated(keep="first")]
        per_category.append(combined)
    merged = per_category[0]
    for other in per_category[1:]:
        merged = merged.join(other, how="outer")
    return merged.sort_index()


def _count_all_rows(
    paths: list[Path],
) -> tuple[dict[Path, int], dict[Path, str]]:
    """Zählt die Zeilen aller Dateien; nicht lesbare Dateien kommen in
    die zweite Rückgabe (Pfad -> Fehlermeldung)."""
    row_counts: dict[Path, int] = {}
    skipped: dict[Path, str] = {}
    for path in paths:
        try:
            row_counts[path] = count_rows(path)
        except DataImportError as err:
            skipped[path] = str(err)
    return row_counts, skipped


def load_files(
    paths: Iterable[Path],
    chunksize: int = config.CHUNK_SIZE,
    on_progress: ProgressCallback | None = None,
) -> tuple[pd.DataFrame, DatasetInfo]:
    """Lädt mehrere SMARD-Dateien und führt sie zu einem DataFrame zusammen.

    Fehlerhafte Dateien werden übersprungen und in
    ``DatasetInfo.skipped`` gemeldet, die übrigen werden weiter geladen.

    Args:
        paths: Pfade zu den CSV-Dateien.
        chunksize: Zeilen pro Chunk.
        on_progress: Rückmeldung für den Fortschrittsbalken.

    Returns:
        Tupel aus zentralem DataFrame (Wide-Format, UTC-Index, inklusive
        abgeleiteter Spalten) und Metadaten.

    Raises:
        DataImportError: Keine einzige Datei konnte geladen werden.
    """
    started = time.perf_counter()
    paths = [Path(path) for path in paths]
    if not paths:
        raise DataImportError("Es wurden keine Dateien ausgewählt.")

    row_counts, skipped = _count_all_rows(paths)
    total_rows = max(sum(row_counts.values()), 1)
    done = 0

    def report_chunk(rows: int) -> None:
        nonlocal done
        done += rows
        if on_progress is not None:
            on_progress(min(done / total_rows, 1.0), f"{done:,} Zeilen")

    frames: dict[str, list[pd.DataFrame]] = {}
    loaded: list[Path] = []
    missing_total = 0
    for path in row_counts:
        try:
            data, info, missing = load_file(path, chunksize, report_chunk)
        except DataImportError as err:
            logger.error("Datei übersprungen: %s", err)
            skipped[path] = str(err)
            continue
        frames.setdefault(info.category, []).append(data)
        loaded.append(path)
        missing_total += missing

    if not frames:
        details = "\n".join(skipped.values())
        raise DataImportError(f"Keine Datei konnte geladen werden.\n{details}")

    merged = add_derived_columns(_merge_categories(frames))
    seconds = time.perf_counter() - started
    info = DatasetInfo(
        files=loaded,
        rows=len(merged),
        first=merged.index.min().to_pydatetime(),
        last=merged.index.max().to_pydatetime(),
        missing_values=missing_total,
        load_seconds=seconds,
        skipped=skipped,
    )
    logger.info("%d Dateien, %d Zeilen in %.1f s geladen",
                len(loaded), len(merged), seconds)
    return merged, info


def find_csv_files(directory: Path) -> list[Path]:
    """Sucht alle CSV-Dateien in einem Ordner (alphabetisch sortiert)."""
    return sorted(Path(directory).glob("*.csv"))
