"""Dataclasses für Filter, Dateiinformationen und Ergebnisse.

Die Schichten tauschen statt loser Dictionaries diese typisierten Objekte
aus. Das macht Schnittstellen selbsterklärend und Fehler früh sichtbar.

Verantwortlich: Rolle 1 (Daten)
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class FileInfo:
    """Aus Dateiname bzw. Kopfzeile erkannte Eigenschaften einer SMARD-CSV.

    Attributes:
        path: Pfad zur Datei.
        category: ``"generation"``, ``"consumption"`` oder ``"price"``.
        start: Beginn des Zeitraums laut Dateiname (falls erkennbar).
        end: Ende des Zeitraums laut Dateiname (falls erkennbar).
        resolution: Auflösung laut Dateiname, z. B. ``"Viertelstunde"``.
    """

    path: Path
    category: str
    start: datetime | None = None
    end: datetime | None = None
    resolution: str | None = None


@dataclass(frozen=True)
class FilterSettings:
    """Filtereinstellungen aus der Filterleiste der GUI.

    Attributes:
        start: Erster Tag (einschließlich).
        end: Letzter Tag (einschließlich).
        sources: Ausgewählte Energieträger (interne Spaltennamen).
        resolution: Pandas-Frequenz, z. B. ``"15min"``, ``"1h"``, ``"1D"``.
        price_threshold: Schwellwert in €/MWh für die Preisanalyse,
            z. B. ``0.0`` für negative Preise.
        min_renewable_share: Optional nur Zeilen mit mindestens diesem
            EE-Anteil in Prozent behalten.
    """

    start: date
    end: date
    sources: tuple[str, ...]
    resolution: str = "1D"
    price_threshold: float | None = None
    min_renewable_share: float | None = None


@dataclass
class DatasetInfo:
    """Metadaten zum geladenen Datenbestand (für die Statusleiste).

    Attributes:
        files: Erfolgreich geladene Dateien.
        rows: Anzahl Zeilen im zusammengeführten DataFrame.
        first: Erster Zeitstempel (UTC).
        last: Letzter Zeitstempel (UTC).
        missing_values: Anzahl fehlender Werte ("-") in den Rohdaten.
        load_seconds: Ladezeit in Sekunden.
        skipped: Übersprungene Dateien mit Fehlermeldung.
    """

    files: list[Path]
    rows: int
    first: datetime
    last: datetime
    missing_values: int
    load_seconds: float = 0.0
    skipped: dict[Path, str] = field(default_factory=dict)


@dataclass
class AnalysisResult:
    """Ergebnis einer Analyse: Tabelle plus Kennzahlen.

    Attributes:
        title: Aussagekräftiger Titel, wird auch als Tabellen-/Charttitel
            verwendet.
        table: Ergebnistabelle.
        metrics: Einzelne Kennzahlen, z. B. ``{"r2": 0.93}``.
    """

    title: str
    table: pd.DataFrame
    metrics: dict[str, float] = field(default_factory=dict)
