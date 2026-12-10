# Quellen

Format: Herausgeber (Jahr): Titel. URL, abgerufen am TT.MM.JJJJ.
Bitte an die Zitierregeln des Kurses anpassen, falls diese ein anderes
Format verlangen.

## Daten

Alle Daten: **Bundesnetzagentur | SMARD.de**, Lizenz
[Creative Commons Namensnennung 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.de).
Heruntergeladen am 05.12.2026 über das
[SMARD-Downloadcenter](https://www.smard.de/home/downloadcenter/download-marktdaten/)
(Spiegel für das Team: <https://cloud.th-luebeck.de/index.php/s/7RrkoGAZYEz6wMD>).

| Datenreihe | Auflösung | Zeiträume der Dateien |
|------------|-----------|-----------------------|
| Realisierte Erzeugung | Viertelstunde | 01.01.2015–01.02.2020; 02.02.2020–01.01.2027 |
| Realisierter Stromverbrauch | Viertelstunde | 01.01.2015–01.02.2020; 01.02.2020–01.01.2027 |
| Großhandelspreise (Day-Ahead) | Stunde, ab 01.10.2025 Viertelstunde | 01.01.2015–01.02.2020; 01.02.2020–01.03.2025; 02.03.2025–01.01.2027 |

* Bundesnetzagentur (2026): SMARD Strommarktdaten, Downloadcenter.
  https://www.smard.de/home/downloadcenter/download-marktdaten/, abgerufen am 05.12.2026.
* Bundesnetzagentur (2026): SMARD Datennutzung und Lizenz.
  https://www.smard.de/home/datennutzung, abgerufen am 05.12.2026.
  **Hinweis:** SMARD weist darauf hin, dass die Lizenzbedingungen für
  Großhandelspreise geprüft werden. Vor der Abgabe erneut kontrollieren.
* Bundesnetzagentur (2025): Großhandelspreise in 15-Minuten-Auflösung ab
  01.10.2025. https://www.smard.de, abgerufen am 05.12.2026.

Die Beispieldateien unter `tests/fixtures/` sind künstlich erzeugt
(`scripts/make_fixtures.py`) und bilden nur das SMARD-Dateiformat nach.

## Bibliotheken

| Bibliothek | Mindestversion | Lizenz | Zweck | Link |
|------------|----------------|--------|-------|------|
| pandas | 2.2 | BSD-3-Clause | Einlesen, Bereinigung, Zeitreihen | https://pandas.pydata.org |
| numpy | 1.26 | BSD-3-Clause | Korrelation, Regression im Streudiagramm | https://numpy.org |
| matplotlib | 3.8 | Matplotlib License (PSF-basiert) | Diagramme, Einbettung in Tkinter | https://matplotlib.org |
| seaborn | 0.13 | BSD-3-Clause | Heatmap, Streudiagramm | https://seaborn.pydata.org |
| customtkinter | 5.2 | MIT | Oberfläche | https://customtkinter.tomschimansky.com |
| scikit-learn | 1.4 | BSD-3-Clause | Lineare Regression, R², MAE | https://scikit-learn.org |
| tabulate | 0.9 | MIT | Tabellen in der Konsole | https://github.com/astanin/python-tabulate |
| openpyxl | 3.1 | MIT | Excel-Export | https://openpyxl.readthedocs.io |
| streamlit | 1.46 | Apache-2.0 | Web-Oberfläche | https://streamlit.io |
| plotly | 5.24 | MIT | Interaktive Diagramme der Web-Oberfläche | https://plotly.com/python/ |
| requests | 2.31 | Apache-2.0 | Abruf der SMARD-Schnittstelle | https://requests.readthedocs.io |
| flake8 (Entwicklung) | 7.0 | MIT | PEP8-Prüfung | https://flake8.pycqa.org |
| pytest (Entwicklung) | 8.0 | MIT | Tests | https://docs.pytest.org |

Aus der Standardbibliothek: re, dataclasses, typing, pathlib, logging,
concurrent.futures, queue, json, threading, zoneinfo, argparse, datetime, tkinter (filedialog,
messagebox, ttk).

## Schriften

* Fraunces, © The Fraunces Project Authors, SIL Open Font License 1.1,
  https://github.com/undercasetype/Fraunces (Dateien über Fontsource).
* IBM Plex Sans und IBM Plex Mono, © IBM Corp., SIL Open Font License
  1.1, https://github.com/IBM/plex (Dateien über Fontsource).
* Lizenztexte liegen unter `static/fonts/`.

## Rechtsquelle

* Ausbauziel 80 % Erneuerbare am Bruttostromverbrauch bis 2030:
  § 1 Abs. 2 EEG 2023, https://www.gesetze-im-internet.de/eeg_2014/__1.html

## Dokumentationen und Vorlagen

* pandas-Dokumentation: `read_csv` mit `chunksize`, `tz_localize`
  (Parameter `ambiguous`, `nonexistent`), `resample`.
  https://pandas.pydata.org/docs/
* Matplotlib: Einbettung in Tk (`FigureCanvasTkAgg`,
  `NavigationToolbar2Tk`). https://matplotlib.org/stable/gallery/user_interfaces/embedding_in_tk_sgskip.html
* Streamlit-Dokumentation (Navigation, Caching, Widgets).
  https://docs.streamlit.io
* Plotly-Dokumentation (graph_objects). https://plotly.com/python/
* SMARD-JSON-Schnittstelle (Endpunkte und Filter-IDs), inoffiziell
  dokumentiert vom Projekt bundesAPI: https://github.com/bundesAPI/smard-api
  (Daten selbst: Bundesnetzagentur | SMARD.de, CC BY 4.0).
* CustomTkinter-Dokumentation. https://customtkinter.tomschimansky.com/documentation/
* scikit-learn: `LinearRegression`, `r2_score`, `mean_absolute_error`.
  https://scikit-learn.org/stable/modules/linear_model.html
* Bausteine der Datenanalyse (2024): Anwendungsbaustein
  Energiedatenanalyse (Einlesen von SMARD-CSVs mit pandas).
  https://bausteine-der-datenanalyse.github.io/a-energiedatenanalyse/

(Abrufdatum jeweils beim Eintragen ergänzen.)

## Hilfsmittel

* KI-Assistent Claude (Anthropic) wurde zur Erstellung des Projektkonzepts
  und eines ersten Code-Entwurfs genutzt. **Vor der Abgabe klären, ob und
  in welcher Form KI-Hilfsmittel laut Kursregeln erlaubt sind und
  angegeben werden müssen**, und hier entsprechend dokumentieren.
