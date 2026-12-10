"""Dateidialoge sowie Fehler- und Info-Meldungen.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

from pathlib import Path
from tkinter import filedialog, messagebox

from energiewende import __version__, config

INFO_TEXT = f"""{config.APP_NAME} {__version__}

Analyse von Strommix und Strompreisen in Deutschland.
Projekt im Fach Python-Erweiterung, TH Lübeck.

Datenquelle:
Bundesnetzagentur | SMARD.de (www.smard.de)
Lizenz: Creative Commons Namensnennung 4.0 (CC BY 4.0)
Abgerufen am {config.DATA_RETRIEVED}

Hinweise zu den Daten:
• Zeitstempel liegen in deutscher Ortszeit vor und werden intern in UTC
  umgerechnet (Zeitumstellung im März und Oktober).
• Day-Ahead-Preise gibt es bis 30.09.2025 stündlich, ab 01.10.2025
  viertelstündlich. Preisanalysen rechnen deshalb immer mit Stundenwerten.
• Bis 30.09.2018 gilt der Preis des Marktgebiets DE/AT/LU, danach DE/LU.
• Die Prognose ist eine lineare Trendfortschreibung, keine
  wissenschaftliche Vorhersage. Korrelation bedeutet keine Kausalität.

Tastenkürzel: Strg+O Daten laden · Strg+E Exportieren · Enter Anwenden
"""


def _initial_dir() -> str:
    """Erster vorhandener Datenordner als Startordner des Dialogs."""
    existing = [path for path in config.DATA_DIRS if path.is_dir()]
    return str(existing[0] if existing else Path.home())


def ask_csv_files(parent) -> list[Path]:
    """Dateidialog mit Mehrfachauswahl für SMARD-CSV-Dateien."""
    names = filedialog.askopenfilenames(
        parent=parent,
        title="SMARD-CSV-Dateien auswählen",
        initialdir=_initial_dir(),
        filetypes=[("CSV-Dateien", "*.csv"), ("Alle Dateien", "*.*")],
    )
    return [Path(name) for name in names]


def ask_export_path(parent, default_name: str) -> Path | None:
    """Speichern-Dialog für den Export als CSV oder Excel."""
    name = filedialog.asksaveasfilename(
        parent=parent,
        title="Tabelle exportieren",
        initialfile=default_name,
        defaultextension=".xlsx",
        filetypes=[("Excel-Datei", "*.xlsx"), ("CSV-Datei", "*.csv")],
    )
    return Path(name) if name else None


def show_error(parent, title: str, message: str) -> None:
    """Zeigt eine Fehlermeldung."""
    messagebox.showerror(title, message, parent=parent)


def show_warning(parent, title: str, message: str) -> None:
    """Zeigt eine Warnung (z. B. übersprungene Dateien)."""
    messagebox.showwarning(title, message, parent=parent)


def show_info(parent, title: str = "Info und Quellen",
              message: str = INFO_TEXT) -> None:
    """Zeigt den Info-Dialog mit Quellen und Lizenz."""
    messagebox.showinfo(title, message, parent=parent)
