"""Export von Ergebnistabellen als CSV und Excel sowie Konsolenausgabe.

Jede exportierte Datei enthält die Quellenzeile der Bundesnetzagentur,
wie es die Lizenz CC BY 4.0 verlangt.

Verantwortlich: Rolle 2 (Analyse)
"""

import logging
from pathlib import Path

import pandas as pd
from tabulate import tabulate

from energiewende import config
from energiewende.data.exceptions import InvalidInputError

logger = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = (".csv", ".xlsx")


def export_csv(table: pd.DataFrame, path: Path) -> Path:
    """Speichert eine Tabelle als CSV (Semikolon, Dezimalkomma).

    Das Format öffnet sich in einem deutschen Excel direkt richtig.

    Raises:
        PermissionError: Die Datei ist z. B. noch in Excel geöffnet.
    """
    path = Path(path)
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        table.to_csv(handle, sep=";", decimal=",", float_format="%.2f")
        handle.write(f"\n{config.SOURCE_NOTE}\n")
    logger.info("CSV exportiert: %s", path)
    return path


def export_excel(table: pd.DataFrame, path: Path,
                 sheet_name: str = "Ergebnis") -> Path:
    """Speichert eine Tabelle als Excel-Datei (über openpyxl).

    Unter der Tabelle steht die Quellenzeile, die Spaltenbreiten werden an
    den Inhalt angepasst.

    Raises:
        PermissionError: Die Datei ist z. B. noch in Excel geöffnet.
    """
    path = Path(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        table.to_excel(writer, sheet_name=sheet_name)
        sheet = writer.sheets[sheet_name]
        sheet.cell(row=len(table) + 3, column=1, value=config.SOURCE_NOTE)
        for cells in sheet.iter_cols(min_row=1, max_row=len(table) + 1):
            width = max(len(str(cell.value or "")) for cell in cells)
            sheet.column_dimensions[cells[0].column_letter].width = min(
                width + 2, 40
            )
    logger.info("Excel exportiert: %s", path)
    return path


def export_table(table: pd.DataFrame, path: Path) -> Path:
    """Exportiert je nach Dateiendung als CSV oder Excel.

    Raises:
        InvalidInputError: Dateiendung wird nicht unterstützt.
        PermissionError: Datei ist geöffnet oder schreibgeschützt.
    """
    suffix = Path(path).suffix.lower()
    if suffix == ".csv":
        return export_csv(table, path)
    if suffix == ".xlsx":
        return export_excel(table, path)
    raise InvalidInputError(
        f"Dateiendung „{suffix}“ wird nicht unterstützt, bitte .csv oder "
        ".xlsx wählen.",
        "export",
    )


def format_table(table: pd.DataFrame, title: str = "",
                 decimals: int = 1) -> str:
    """Formatiert eine Tabelle mit ``tabulate`` für Konsole und Log."""
    # NaN als None übergeben, damit tabulate „–“ statt „nan“ zeigt
    cleaned = table.astype(object).where(table.notna(), None)
    body = tabulate(
        cleaned, headers="keys", tablefmt="github",
        floatfmt=f",.{decimals}f", missingval="–",
    )
    parts = [title, "=" * len(title), body] if title else [body]
    return "\n".join(parts + [config.SOURCE_NOTE])


def print_table(table: pd.DataFrame, title: str = "",
                decimals: int = 1) -> None:
    """Gibt eine Tabelle formatiert auf der Konsole aus (M12)."""
    print(format_table(table, title, decimals))
    print()
