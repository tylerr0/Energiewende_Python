"""Eigene Ausnahmen. Sie werden erst in der Oberfläche abgefangen und dort
als verständliche Meldung angezeigt.

Verantwortlich: Rolle 1 (Daten)
"""


class AnalyzerError(Exception):
    """Basisklasse aller fachlichen Fehler."""


class DataImportError(AnalyzerError):
    """Datei fehlt, ist nicht lesbar oder leer."""


class InvalidFormatError(DataImportError):
    """Falsches Trennzeichen oder fehlende SMARD-Spalten."""


class InvalidInputError(AnalyzerError):
    """Ungültige Eingabe; ``field`` nennt das Feld, das markiert wird."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class EmptySelectionError(AnalyzerError):
    """Der Filter liefert 0 Zeilen."""


class AnalysisError(AnalyzerError):
    """Analyse nicht möglich, z. B. zu wenige Jahre für die Regression."""


class SmardConnectionError(DataImportError):
    """SMARD.de ist nicht erreichbar oder liefert unerwartete Daten."""
