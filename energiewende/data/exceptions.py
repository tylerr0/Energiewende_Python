"""Eigene Ausnahmeklassen des EnergieWende-Analyzers.

Jeder erwartbare Fehler wird in der Daten- oder Analyseschicht als eine
dieser Ausnahmen ausgelöst und erst in der GUI abgefangen. Dort bekommt
der Nutzer eine verständliche Meldung, die App stürzt nie ab.

Verantwortlich: Rolle 1 (Daten)
"""


class AnalyzerError(Exception):
    """Basisklasse aller fachlichen Fehler."""


class DataImportError(AnalyzerError):
    """Datei fehlt, ist nicht lesbar oder leer."""


class InvalidFormatError(DataImportError):
    """Falsches Trennzeichen oder fehlende SMARD-Spalten."""


class InvalidInputError(AnalyzerError):
    """Ungültiges Datum, Von > Bis oder Schwellwert keine Zahl.

    Attributes:
        field: Name des Eingabefelds, das den Fehler verursacht hat. Die GUI
            markiert genau dieses Feld rot.
    """

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class EmptySelectionError(AnalyzerError):
    """Der Filter liefert 0 Zeilen."""


class AnalysisError(AnalyzerError):
    """Analyse nicht möglich, z. B. zu wenige Jahre für die Regression."""


class SmardConnectionError(DataImportError):
    """SMARD.de ist nicht erreichbar oder liefert unerwartete Daten."""
