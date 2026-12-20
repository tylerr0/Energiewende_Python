"""Dataclasses, die zwischen Daten-, Analyse- und Oberflächenschicht
ausgetauscht werden.

Verantwortlich: Rolle 1 (Daten)
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class FileInfo:
    """Aus Dateiname und Kopfzeile erkannte Eigenschaften einer SMARD-CSV."""

    path: Path
    category: str  # "generation", "consumption" oder "price"
    start: datetime | None = None
    end: datetime | None = None
    resolution: str | None = None  # z. B. "Viertelstunde"


@dataclass(frozen=True)
class FilterSettings:
    """Geprüfte Filtereinstellungen aus der Oberfläche."""

    start: date
    end: date
    sources: tuple[str, ...]
    resolution: str = "1D"  # Pandas-Frequenz, z. B. "15min" oder "1h"
    price_threshold: float | None = None  # €/MWh
    min_renewable_share: float | None = None  # Prozent


@dataclass
class DatasetInfo:
    """Metadaten zum geladenen Datenbestand (für die Statusleiste)."""

    files: list[Path]
    rows: int
    first: datetime
    last: datetime
    missing_values: int
    load_seconds: float = 0.0
    skipped: dict[Path, str] = field(default_factory=dict)


@dataclass
class AnalysisResult:
    """Ergebnis einer Analyse: Titel, Tabelle und Kennzahlen."""

    title: str
    table: pd.DataFrame
    metrics: dict[str, float] = field(default_factory=dict)
