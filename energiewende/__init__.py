"""EnergieWende-Analyzer: Strommix und Strompreise in Deutschland.

Das Paket ist in drei Schichten aufgeteilt, die den drei Rollen im Team
entsprechen:

* ``energiewende.data``: Import, Erkennung und Bereinigung der SMARD-CSVs
* ``energiewende.analysis``: Kennzahlen, Korrelation, Prognose und Export
* ``energiewende.gui``: Oberfläche mit CustomTkinter und Matplotlib

Abhängigkeiten laufen nur von oben nach unten: Die GUI nutzt Analyse und
Daten, die Analyse nutzt die Daten, aber nie umgekehrt.
"""

__version__ = "0.1.0"
