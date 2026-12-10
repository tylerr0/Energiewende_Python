# EnergieWende-Analyzer

Interaktive Analyse der Energiewende: eine Python-App, die die offiziellen
Strommarktdaten der Bundesnetzagentur (SMARD.de) einliest, bereinigt,
analysiert und verständlich darstellt. Hauptoberfläche ist eine moderne
Web-Oberfläche (Streamlit, läuft lokal im Browser), die sich an Laien
richtet: die wichtigsten Zahlen auf einen Blick, eine Seite je Frage.
Die Desktop-App (CustomTkinter) bleibt als Ausweichlösung erhalten.

Projekt im Fach **Python-Erweiterung**, TH Lübeck.

## Forschungsfragen

| Nr. | Frage | Tab in der App |
|-----|-------|----------------|
| F1 | Wie hat sich der Anteil von Wind und Solar seit 2015 entwickelt? | Web: Start, Strommix · Desktop: Übersicht |
| F2 | Wann gibt es negative Strompreise, und hängen sie mit viel Wind/Sonne zusammen? | Web: Negative Preise · Desktop: Negative Preise |
| F3 | Wie sieht ein typischer Tag im Sommer vs. Winter aus? | Web: Tagesverlauf · Desktop: Tagesprofil |
| F4 | Wie hoch ist der EE-Anteil 2030, wenn der Trend anhält? | Web: Ausblick 2030 · Desktop: Trend & Prognose |

## Installation

Voraussetzung: Python 3.11 oder neuer mit Tkinter (unter Windows und macOS
bei python.org-Installationen enthalten, unter Linux ggf. `python3-tk`).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Für Entwicklung (Tests, flake8) zusätzlich:

```bash
pip install -r requirements-dev.txt
```

## Start

```bash
python main.py --update             # einmalig: echte Daten von SMARD.de holen
python main.py                      # Web-Oberfläche (öffnet den Browser)
streamlit run app.py                # dasselbe direkt mit Streamlit
python main.py --desktop            # Desktop-App (CustomTkinter)
python main.py --desktop --demo     # Desktop-App mit Beispieldaten
python main.py --summary Energiewende_Python_Daten   # nur Konsole (tabulate)
```

Die Web-Oberfläche nimmt zuerst die von SMARD.de abgerufenen Daten aus
`data/smard_live/`, sonst alle CSVs aus
`Energiewende_Python_Daten/` (oder dem Ordner aus der Umgebungsvariable
`ENERGIEWENDE_DATA_DIR`). Liegt dort nichts, zeigt sie die Beispieldaten
mit deutlichem Hinweis. Eigene Dateien lassen sich auch in der
Seitenleiste hochladen. Sie läuft komplett lokal, es wird nichts ins
Internet hochgeladen.

## Daten beschaffen

Die Rohdaten liegen **nicht** im Repository (zu groß). Drei Wege:

0. **Automatisch (empfohlen):** In der Web-Oberfläche links auf „Echte
   Daten von SMARD laden“ klicken oder `python main.py --update` ausführen.
   Die App nutzt die offene JSON-Schnittstelle von SMARD.de (keine
   Anmeldung, Lizenz CC BY 4.0, `energiewende/data/smard_api.py`). Der
   erste Abruf lädt alle Stundenwerte seit 2015 (einige Minuten, rund
   10.000 kleine Anfragen). Danach holt jede Aktualisierung nur die beiden
   neuesten Wochen je Zeitreihe (Sekunden). Bei geöffneter Web-App
   passiert das stündlich automatisch (abschaltbar). Ohne Internet läuft
   die App mit dem letzten gespeicherten Stand weiter. Erzeugungsdaten
   erscheinen bei SMARD mit einigen Stunden Verzögerung.
1. Schnell: Download aus der Team-Cloud
   <https://cloud.th-luebeck.de/index.php/s/7RrkoGAZYEz6wMD> und in den
   Ordner `Energiewende_Python_Daten/` im Projektordner entpacken.
2. Original: [SMARD-Downloadcenter](https://www.smard.de/home/downloadcenter/download-marktdaten/)
   mit **deutscher Spracheinstellung**, Format CSV:
   * Oberkategorie „Stromerzeugung“ → „Realisierte Erzeugung“, Viertelstunde
   * Oberkategorie „Stromverbrauch“ → „Realisierter Stromverbrauch“, Viertelstunde
   * Oberkategorie „Markt“ → „Großhandelspreise“, Auflösung Stunde bzw.
     Viertelstunde ab 01.10.2025

Die Dateinamen von SMARD (z. B.
`Realisierte_Erzeugung_201501010000_202002010000_Viertelstunde.csv`) bitte
nicht ändern; die App erkennt daran Kategorie und Zeitraum. Mehrere Dateien
pro Kategorie (z. B. 2015–2020 und 2020–2027) werden automatisch
zusammengeführt, Überschneidungen entfernt.

Für Tests und eine Offline-Demo liegen kleine Beispieldateien unter
`tests/fixtures/`. **Achtung:** Diese Werte sind künstlich erzeugt
(`scripts/make_fixtures.py`), nur das Format entspricht SMARD. Für die
Präsentation immer die echten Daten verwenden.

## Gestaltung der Web-Oberfläche

Die Web-App ist wie die Datenseite einer Tageszeitung gestaltet
(„Stromzeitung“): Papierton, Serifenschrift Fraunces für Überschriften
und große Zahlen, IBM Plex Mono für Messwerte und Quellenzeilen,
Signalgelb als einzige Auszeichnungsfarbe. Die Schriften liegen unter
`static/fonts/` (SIL Open Font License) und werden lokal ausgeliefert,
also ohne Anfrage an Google Fonts. Unter jedem Diagramm steht eine
Quellenzeile mit Link zu SMARD.

Seiten: **Jetzt** (letzte Messstunde, Strompreis-Uhr für heute und morgen
mit den günstigsten Stunden, aktueller Mix, Jahreszahlen), **Strommix**
(Mix nach Energieträgern mit Filter, Ökostrom-Anteil, typischer Tag),
**Preise** (negative Preise, Korrelation), **Ausblick 2030** (Trend),
**Daten & Quellen** (Tabellen mit Download, Quellen, Methodik, eigene
CSVs).

## Bedienung der Web-Oberfläche

* Navigation oben, darunter der Stand der Live-Daten mit Knopf
  „Aktualisieren“ und Schalter für die stündliche Aktualisierung.
* Zeitraum als Schnellwahl (7 Tage, 30 Tage, 12 Monate, Alles) oder
  „Eigener“ mit Datumsfeld (Tastatur oder Kalender). Die Auswahl bleibt
  beim Seitenwechsel erhalten.
* Preisschwelle auf der Seite „Preise“, eigene CSVs unter „Daten &
  Quellen“.
* Alle Diagramme sind interaktiv (Werte beim Darüberfahren, Zoom).
* Farben je Energieträgergruppe sind fest und mit dem Farbprüfskript auf
  Unterscheidbarkeit bei Farbfehlsichtigkeit geprüft.

## Bedienung der Desktop-App

* **Daten laden** (Strg+O): eine oder mehrere SMARD-CSVs auswählen. Der
  Import läuft im Hintergrund, die Statusleiste zeigt Fortschritt, Zeilen
  und Ladezeit.
* **Filterleiste** links: Zeitraum (TT.MM.JJJJ), Energieträger, Auflösung,
  Preis-Schwellwert. **Enter** oder „Anwenden“ übernimmt die Eingaben.
  Ungültige Eingaben werden rot markiert.
* **Tabs**: Übersicht · Negative Preise · Tagesprofil · Trend & Prognose ·
  Daten. Jedes Diagramm hat eine Navigationsleiste (Zoom, Verschieben,
  Speichern als PNG).
* **Export** (Strg+E): die Tabelle im Daten-Tab als Excel (`.xlsx`) oder
  CSV, jeweils mit Quellenzeile. Zusätzlich erscheint sie mit `tabulate`
  in der Konsole.
* **Info & Quellen**: Lizenz, Datenhinweise, Tastenkürzel.

## Architektur

Strikte 3-Schichten-Architektur, eine Schicht je Rolle. Abhängigkeiten
laufen nur von oben nach unten; `data/` und `analysis/` importieren nie
GUI-Bibliotheken und sind ohne Fenster testbar.

```
┌─────────────── web/ (Streamlit) und gui/ (Desktop), Rolle 3 ───────────┐
│ web: app.py pages.py charts.py components.py state.py                  │
│ gui: app.py filter_panel.py charts.py table_view.py dialogs.py         │
└───────────────┬────────────────────────────────────────▲───────────────┘
                │ FilterSettings                         │ AnalysisResult
┌───────────────▼──────────── analysis/ (Rolle 2) ───────┴───────────────┐
│ statistics.py  correlation.py  forecast.py  export.py                  │
└───────────────┬────────────────────────────────────────▲───────────────┘
                │                                        │ DataFrame (UTC)
┌───────────────▼────────────── data/ (Rolle 1) ─────────┴───────────────┐
│ loader.py  parser.py  cleaner.py  filters.py  models.py  smard_api.py  │
└────────────────────────────────────────────────────────────────────────┘
                     ▲ SMARD-CSV (Semikolon, deutsches Zahlenformat)
```

```
├── main.py                 Einstiegspunkt (GUI oder --summary)
├── energiewende/
│   ├── config.py           Spaltenzuordnung, Farben, Pfade, Konstanten
│   ├── data/               Import, Regex-Erkennung, Bereinigung, Filter
│   ├── analysis/           Kennzahlen, Korrelation, Regression, Export
│   ├── web/                Streamlit-Web-Oberfläche (Hauptoberfläche)
│   └── gui/                CustomTkinter-Desktop-App (Ausweichlösung)
├── app.py                  Startdatei der Web-Oberfläche
├── tests/                  pytest, Fixtures unter tests/fixtures/
├── scripts/                make_fixtures.py (Beispieldaten erzeugen)
├── data/raw/               optional: eigene SMARD-CSVs (nicht im Repo)
├── data/smard_live/        automatisch abgerufene SMARD-Daten (nicht im Repo)
├── requirements.txt        Laufzeit-Bibliotheken
├── requirements-dev.txt    flake8, pytest, pytest-cov
└── QUELLEN.md              Daten-, Bibliotheks- und Hilfsmittelquellen
```

### Wichtige Datendetails

* Zeitstempel kommen in deutscher Ortszeit. Bei der Zeitumstellung im
  Oktober gibt es 02:00–02:59 doppelt, im März fehlt diese Stunde. Der
  Cleaner rechnet alles eindeutig nach UTC um (`cleaner.localize_timestamps`).
* Day-Ahead-Preise sind bis 30.09.2025 stündlich, ab 01.10.2025
  viertelstündlich. Alle Preisanalysen rechnen daher auf Stundenbasis:
  Erzeugung wird summiert, Viertelstundenpreise werden gemittelt.
* Bis 30.09.2018 gilt der Preis des Marktgebiets DE/AT/LU, danach DE/LU.
* Der EE-Anteil bezieht sich auf die Erzeugung (nicht den Verbrauch).
* Die Prognose ist eine **lineare Trendfortschreibung** auf vollständige
  Kalenderjahre und wird auf 0–100 % begrenzt.

## Nachweis der Bewertungskriterien

| Kriterium | Wo im Code |
|-----------|------------|
| GUI | `web/` (Streamlit: Navigation, Live-Lage, interaktive Plotly-Charts) und `gui/app.py` (CustomTkinter-Desktop, wie in der Projektvorstellung) |
| Große Datenmengen | `data/smard_api.py` + `data/loader.py`: über 400.000 Viertelstunden seit 2015, rund 10.000 Wochenblöcke je Abruf, chunkweises Einlesen |
| Tastatur + Datei | `web/app.py` (Zeitraum, eigenes Datum), `web/pages.py` (Preisschwelle, CSV-Upload), `gui/filter_panel.py`, `gui/dialogs.py` |
| Tabellarische Ausgabe | `gui/table_view.py`, `analysis/export.py` (tabulate, CSV, Excel) |
| ≥ 5 Libraries | pandas, numpy, matplotlib, seaborn, customtkinter, scikit-learn, tabulate, openpyxl, streamlit, plotly |
| Generator | `data/loader.py: iter_chunks()` (`yield` je Chunk), `count_rows()` |
| Regex | `data/parser.py` (Dateiname, Spaltennamen), `data/filters.py` (Datumseingabe) |
| Lambdas | `analysis/statistics.py: sort_table()`, `analysis/live.py: cheapest_window()`, `web/pages.py: TABLES`, `gui/table_view.py: sort_by()` |
| **kwargs | alle Diagrammfunktionen in `web/charts.py` und `gui/charts.py` |
| Exceptions | `data/exceptions.py` (u. a. `SmardConnectionError`), `gui/app.py: safe_callback()`, Offline-Fallback in `web/app.py` |
| List Comprehensions | z. B. `parser.normalize_columns()`, `cleaner.clean()`, `statistics.summary_table()` |
| Doku / PEP8 | Docstrings (Google-Stil), Type Hints, Dataclasses (`data/models.py`), `flake8` ohne Meldung |

## Tests und Qualität

```bash
pytest                                  # alle Tests
pytest --cov=energiewende               # mit Testabdeckung
flake8                                  # PEP8, Ziel: keine Meldung
```

Stand: 122 Tests, Abdeckung der Daten- und Analyseschicht über 90 %,
flake8 ohne Meldung. Die Fehlerfälle aus der Projektvorstellung
(fehlerhafte Datei, falsches Format, ungültige Eingabe, leerer Zeitraum)
haben je eigene Tests in `tests/test_loader.py` und `tests/test_filters.py`.

## Rollen

| Rolle | Verantwortung | Module |
|-------|---------------|--------|
| 1 · Daten | Import, Generator, Regex, Bereinigung, Exceptions | `energiewende/data/`, `config.py` |
| 2 · Analyse | Statistik, Regression, Tabellen, Export, README/Quellen | `energiewende/analysis/` |
| 3 · GUI & Visualisierung | Web-Oberfläche, Desktop-App, Charts | `energiewende/web/`, `energiewende/gui/`, `main.py`, `app.py` |

Namen bitte eintragen. Jede Person sollte ihren Teil in der Fragerunde
Zeile für Zeile erklären können.

## Bekannte Einschränkungen

* Nur deutsche SMARD-Exporte (Datumsformat TT.MM.JJJJ, Dezimalkomma).
* Die Prognose ist keine wissenschaftliche Vorhersage, und eine
  Korrelation zwischen Preis und EE-Anteil beweist keine Kausalität.
* Sehr feine Auflösungen über lange Zeiträume (z. B. Viertelstunde über
  10 Jahre) werden im Übersichts-Diagramm abgelehnt; bitte gröber wählen.

## Abgabe-Checkliste

- [ ] Mit dem Dozenten klären, dass die Web-Oberfläche (Streamlit) statt der angekündigten CustomTkinter-App als GUI zählt
- [ ] Echte SMARD-Daten geladen, alle vier Fragen live beantwortet
- [ ] Abrufdatum in `energiewende/config.py` (`DATA_RETRIEVED`) und `QUELLEN.md` aktuell
- [ ] **Lizenz der Großhandelspreise auf [SMARD Datennutzung](https://www.smard.de/home/datennutzung) erneut geprüft**
- [ ] Frisches venv: `pip install -r requirements.txt`, `python main.py` startet
- [ ] `pytest` grün, `flake8` ohne Meldung
- [ ] Screenshots unter `docs/screenshots/`, Ladezeit im README notiert
- [ ] Namen bei Rollen eingetragen, Formblatt ausgefüllt und unterschrieben
- [ ] Abgabe spätestens eine Woche vor der Präsentation

## Lizenz

Code: MIT (siehe `LICENSE`). Daten: Bundesnetzagentur | SMARD.de,
CC BY 4.0.
