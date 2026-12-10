"""Einstiegspunkt des EnergieWende-Analyzers.

Aufrufe:
    python main.py                       Web-Oberfläche im Browser starten
    python main.py --desktop             Desktop-App (CustomTkinter)
    python main.py --desktop --demo      Desktop-App mit Beispieldaten
    python main.py --desktop DATEI.csv   Desktop-App, Dateien direkt laden
    python main.py --summary ORDNER      Kennzahlen nur in der Konsole
    python main.py --update              Daten von SMARD.de abrufen

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import argparse
import logging
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from energiewende import config
from energiewende.data.exceptions import AnalyzerError

logger = logging.getLogger("energiewende")


def setup_logging(verbose: bool = False) -> None:
    """Logging in die Konsole und rotierend in logs/analyzer.log (1 MB)."""
    config.LOG_DIR.mkdir(exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
    )
    file_handler = RotatingFileHandler(
        config.LOG_FILE, maxBytes=1_000_000, backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(logging.INFO if verbose else logging.WARNING)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(file_handler)
    root.addHandler(console)


def expand_paths(paths: list[str]) -> list[Path]:
    """Ersetzt Ordner durch die darin enthaltenen CSV-Dateien."""
    from energiewende.data.loader import find_csv_files

    files: list[Path] = []
    for path in map(Path, paths):
        files.extend(find_csv_files(path) if path.is_dir() else [path])
    return files


def print_summary(paths: list[str], threshold: float) -> int:
    """Lädt Dateien und gibt die wichtigsten Tabellen mit tabulate aus.

    Returns:
        Exit-Code (0 = Erfolg, 1 = Fehler).
    """
    from energiewende.analysis.correlation import price_vs_renewables
    from energiewende.analysis.export import print_table
    from energiewende.analysis.forecast import run_forecast
    from energiewende.analysis.statistics import (
        german_number,
        negative_price_stats,
        renewable_share,
    )
    from energiewende.data.loader import load_files

    data, info = load_files(expand_paths(paths))
    print(f"{len(info.files)} Dateien, {german_number(info.rows, 0)} "
          f"Zeilen in {german_number(info.load_seconds)} s geladen\n")
    for path, message in info.skipped.items():
        print(f"Übersprungen: {path.name}: {message}")
    analyses = [
        lambda: renewable_share(data),
        lambda: negative_price_stats(data, threshold),
        lambda: run_forecast(data),
    ]
    for analysis in analyses:
        try:
            result = analysis()
        except AnalyzerError as err:
            print(f"Hinweis: {err}\n")
            continue
        print_table(result.table, result.title)
    try:
        corr = price_vs_renewables(data)
        print(f"Korrelation Preis vs. EE-Anteil: Pearson "
              f"{corr.metrics['pearson']:.2f}, Spearman "
              f"{corr.metrics['spearman']:.2f}")
    except AnalyzerError as err:
        print(f"Hinweis: {err}")
    return 0


def run_update() -> int:
    """Ruft die Daten von SMARD.de ab und zeigt den Fortschritt an.

    Returns:
        Exit-Code (0 = Erfolg, 1 = keine Verbindung).
    """
    from energiewende.data import smard_api

    def show(done: int, total: int) -> None:
        print(f"\rLade Daten von SMARD.de … {done}/{total}", end="",
              flush=True)

    try:
        result = smard_api.update(progress=show)
    except AnalyzerError as err:
        print(f"\nFehler: {err}", file=sys.stderr)
        return 1
    print(f"\n{result.downloads} Wochenblöcke in {result.seconds:.0f} s "
          f"geladen. Dateien in {config.SMARD_LIVE_DIR}:")
    for path in result.files:
        print(f"  {path.name}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Liest die Kommandozeilenparameter."""
    parser = argparse.ArgumentParser(
        description="EnergieWende-Analyzer: Strommix und Strompreise in "
                    "Deutschland (Daten: Bundesnetzagentur | SMARD.de)",
    )
    parser.add_argument("files", nargs="*",
                        help="SMARD-CSV-Dateien oder Ordner")
    parser.add_argument("--summary", action="store_true",
                        help="Kennzahlen in der Konsole statt GUI")
    parser.add_argument("--desktop", action="store_true",
                        help="Desktop-App statt Web-Oberfläche starten")
    parser.add_argument("--update", action="store_true",
                        help="Daten von SMARD.de abrufen und beenden")
    parser.add_argument("--demo", action="store_true",
                        help="mit den Beispieldaten aus tests/fixtures")
    parser.add_argument("--threshold", type=float,
                        default=config.DEFAULT_PRICE_THRESHOLD,
                        help="Preis-Schwellwert in €/MWh (Standard 0)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="ausführliche Ausgabe in der Konsole")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Startet je nach Parametern die Konsolenausgabe oder die GUI."""
    args = parse_args(argv)
    setup_logging(args.verbose)
    if args.update:
        return run_update()
    files = list(args.files)
    if args.demo:
        files += [str(path) for path in config.DEMO_FILES]
    if args.summary:
        if not files:
            print("Bitte Dateien oder einen Ordner angeben, z. B.: "
                  "python main.py --summary Energiewende_Python_Daten")
            return 2
        try:
            return print_summary(files, args.threshold)
        except AnalyzerError as err:
            print(f"Fehler: {err}", file=sys.stderr)
            return 1

    if not args.desktop:
        return run_web()

    from energiewende.gui.app import run

    run(expand_paths(files) if files else None)
    return 0


def run_web() -> int:
    """Startet die Streamlit-Web-Oberfläche (öffnet den Browser)."""
    app = Path(__file__).resolve().parent / "app.py"
    command = [sys.executable, "-m", "streamlit", "run", str(app)]
    return subprocess.call(command)


if __name__ == "__main__":
    sys.exit(main())
