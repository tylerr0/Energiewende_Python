"""Hauptfenster des EnergieWende-Analyzers.

Aufbau: Kopfzeile mit Buttons, Filterleiste links, fünf Tabs rechts
(eine Forschungsfrage je Tab plus Datentabelle) und Statusleiste unten.

Der Import läuft in einem Hintergrund-Thread, damit das Fenster nicht
einfriert. Tkinter ist nicht threadsicher: Der Thread rechnet nur, die
Oberfläche wird ausschließlich im Hauptthread über ``after()``
aktualisiert.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import functools
import logging
import queue
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import customtkinter as ctk
import pandas as pd

from energiewende import config
from energiewende.analysis.correlation import (
    correlation_matrix,
    describe_correlation,
    price_vs_renewables,
)
from energiewende.analysis.export import export_table, print_table
from energiewende.analysis.forecast import run_forecast, yearly_share
from energiewende.analysis.statistics import (
    daily_profile,
    german_number,
    key_figures,
    label,
    negative_price_stats,
    renewable_share,
    season_profiles,
    summary_table,
)
from energiewende.data.exceptions import (
    AnalysisError,
    DataImportError,
    EmptySelectionError,
    InvalidInputError,
)
from energiewende.data.filters import apply_filter, select_period
from energiewende.data.loader import load_files
from energiewende.data.models import (
    AnalysisResult,
    DatasetInfo,
    FilterSettings,
)
from energiewende.gui import dialogs
from energiewende.gui.charts import (
    ChartFrame,
    plot_bars,
    plot_heatmap,
    plot_profiles,
    plot_scatter,
    plot_timeseries,
    plot_trend,
)
from energiewende.gui.filter_panel import FilterPanel
from energiewende.gui.table_view import TableView

logger = logging.getLogger(__name__)

TAB_OVERVIEW = "Übersicht"
TAB_PRICES = "Negative Preise"
TAB_PROFILE = "Tagesprofil"
TAB_TREND = "Trend & Prognose"
TAB_DATA = "Daten"
TABS = (TAB_OVERVIEW, TAB_PRICES, TAB_PROFILE, TAB_TREND, TAB_DATA)

PROFILE_COLUMNS = {
    "EE-Anteil": "renewable_share",
    "Photovoltaik": "solar",
    "Wind Onshore": "wind_onshore",
    "Preis": "price_de_lu",
    "Netzlast": "load",
}
TABLE_CHOICES = (
    "Statistik je Größe",
    "EE-Anteil je Jahr",
    "EE-Anteil je Monat",
    "Negative Preise je Jahr",
    "Trendfortschreibung",
    "Korrelationsmatrix",
)
ALL_YEARS = "alle Jahre"
MAX_PLOT_POINTS = 60_000
TREND_HINT = (
    "Hinweis: lineare Trendfortschreibung der bisherigen Entwicklung, "
    "keine wissenschaftliche Prognose."
)


def safe_callback(method: Callable) -> Callable:
    """Fängt Fehler in GUI-Callbacks ab und zeigt sie verständlich an.

    Dies ist die einzige Stelle im Programm mit ``except Exception``:
    Unerwartete Fehler landen mit Traceback im Log, der Nutzer sieht einen
    Dialog, und die App läuft weiter.
    """

    @functools.wraps(method)
    def wrapper(self: "App", *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except InvalidInputError as err:
            self.filter_panel.mark_error(err.field, str(err))
            self.set_status(str(err), error=True)
        except EmptySelectionError as err:
            self.show_empty(str(err))
        except AnalysisError as err:
            self.set_status(str(err), error=True)
        except DataImportError as err:
            self.set_status("Import fehlgeschlagen", error=True)
            dialogs.show_error(self, "Fehler beim Import", str(err))
        except PermissionError as err:
            dialogs.show_error(
                self, "Datei ist geöffnet",
                f"{err.filename or 'Die Datei'} kann nicht geschrieben "
                "werden. Ist sie noch in Excel geöffnet? Bitte schließen "
                "und erneut versuchen.",
            )
        except Exception:  # bewusst die einzige breite Fehlerbehandlung
            logger.exception("Unerwarteter Fehler in %s", method.__name__)
            dialogs.show_error(
                self, "Unerwarteter Fehler",
                "Es ist ein unerwarteter Fehler aufgetreten. Details stehen "
                f"in {config.LOG_FILE}.",
            )
        return None

    return wrapper


class App(ctk.CTk):
    """Hauptfenster mit Filterleiste, Analyse-Tabs und Statusleiste.

    Args:
        initial_files: Dateien, die direkt nach dem Start geladen werden.
    """

    def __init__(self, initial_files: list[Path] | None = None) -> None:
        super().__init__()
        self.title(config.APP_NAME)
        self.geometry("1400x860")
        self.minsize(1100, 700)

        self.data: pd.DataFrame | None = None
        self.period: pd.DataFrame | None = None
        self.view: pd.DataFrame | None = None
        self.settings: FilterSettings | None = None
        self.dataset: DatasetInfo | None = None
        self.current_result: AnalysisResult | None = None
        self.dirty: set[str] = set()
        self._progress: queue.Queue = queue.Queue()
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._future: Future | None = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self.filter_panel = FilterPanel(self, on_apply=self.apply_filters)
        self.filter_panel.grid(row=1, column=0, sticky="ns", padx=(8, 4),
                               pady=4)
        self._build_tabs()
        self._build_statusbar()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_empty("Bitte über „Daten laden“ (Strg+O) SMARD-CSV-Dateien "
                        "auswählen oder „Beispieldaten“ laden.")
        if initial_files:
            self.after(200, lambda: self.start_loading(initial_files))

    # ------------------------------------------------------------------
    # Aufbau der Oberfläche
    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, corner_radius=0)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.buttons = {
            "load": ctk.CTkButton(header, text="Daten laden (Strg+O)",
                                  command=self.open_files),
            "demo": ctk.CTkButton(header, text="Beispieldaten",
                                  command=self.load_demo,
                                  fg_color="gray45"),
            "export": ctk.CTkButton(header, text="Export (Strg+E)",
                                    command=self.export_current),
            "info": ctk.CTkButton(header, text="Info & Quellen", width=110,
                                  command=lambda: dialogs.show_info(self)),
        }
        for button in self.buttons.values():
            button.pack(side="left", padx=6, pady=8)
        self.files_label = ctk.CTkLabel(header, text="Keine Daten geladen",
                                        anchor="w")
        self.files_label.pack(side="left", padx=12, fill="x", expand=True)
        self.theme_switch = ctk.CTkSwitch(header, text="Dunkel",
                                          command=self._toggle_theme)
        self.theme_switch.pack(side="right", padx=12)

    def _build_tabs(self) -> None:
        self.tabview = ctk.CTkTabview(self, command=self.render_current)
        self.tabview.grid(row=1, column=1, sticky="nsew", padx=(4, 8),
                          pady=(0, 4))
        for name in TABS:
            self.tabview.add(name)
        self._build_overview_tab(self.tabview.tab(TAB_OVERVIEW))
        self._build_prices_tab(self.tabview.tab(TAB_PRICES))
        self._build_profile_tab(self.tabview.tab(TAB_PROFILE))
        self._build_trend_tab(self.tabview.tab(TAB_TREND))
        self._build_data_tab(self.tabview.tab(TAB_DATA))
        self.charts = {
            TAB_OVERVIEW: self.overview_chart,
            TAB_PRICES: self.prices_chart,
            TAB_PROFILE: self.profile_chart,
            TAB_TREND: self.trend_chart,
        }

    def _build_overview_tab(self, tab) -> None:
        self.kpi_frame = ctk.CTkFrame(tab, fg_color="transparent")
        self.kpi_frame.pack(fill="x", pady=(0, 4))
        self.overview_chart = ChartFrame(tab)
        self.overview_chart.pack(fill="both", expand=True)

    def _build_prices_tab(self, tab) -> None:
        self.prices_label = ctk.CTkLabel(tab, text="", anchor="w",
                                         justify="left")
        self.prices_label.pack(fill="x", padx=6)
        self.prices_chart = ChartFrame(tab, cols=2)
        self.prices_chart.pack(fill="both", expand=True)

    def _build_profile_tab(self, tab) -> None:
        self.profile_choice = ctk.CTkSegmentedButton(
            tab, values=list(PROFILE_COLUMNS),
            command=lambda _value: self._rerender(TAB_PROFILE),
        )
        self.profile_choice.set("EE-Anteil")
        self.profile_choice.pack(anchor="w", padx=6, pady=(0, 4))
        self.profile_chart = ChartFrame(tab, cols=2)
        self.profile_chart.pack(fill="both", expand=True)

    def _build_trend_tab(self, tab) -> None:
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.pack(fill="x")
        ctk.CTkLabel(bar, text="Training ab:").pack(side="left", padx=6)
        self.trend_start = ctk.CTkOptionMenu(
            bar, values=[ALL_YEARS], width=120,
            command=lambda _value: self._rerender(TAB_TREND),
        )
        self.trend_start.pack(side="left")
        self.trend_label = ctk.CTkLabel(bar, text="", anchor="w")
        self.trend_label.pack(side="left", padx=12)
        ctk.CTkLabel(tab, text=TREND_HINT, text_color="#b25d00",
                     anchor="w").pack(fill="x", padx=6)
        self.trend_chart = ChartFrame(tab)
        self.trend_chart.pack(fill="both", expand=True)

    def _build_data_tab(self, tab) -> None:
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 4))
        self.table_choice = ctk.CTkOptionMenu(
            bar, values=list(TABLE_CHOICES), width=220,
            command=lambda _value: self._rerender(TAB_DATA),
        )
        self.table_choice.pack(side="left", padx=6)
        ctk.CTkButton(bar, text="Als CSV/Excel exportieren",
                      command=self.export_current).pack(side="left", padx=6)
        self.table_title = ctk.CTkLabel(bar, text="", anchor="w")
        self.table_title.pack(side="left", padx=12)
        self.table_view = TableView(tab)
        self.table_view.pack(fill="both", expand=True)

    def _build_statusbar(self) -> None:
        bar = ctk.CTkFrame(self, corner_radius=0, height=28)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.status_label = ctk.CTkLabel(bar, text="Bereit", anchor="w")
        self.status_label.pack(side="left", padx=8, fill="x", expand=True)
        self.progress = ctk.CTkProgressBar(bar, width=220)
        self.progress.set(0)
        self.progress.pack(side="right", padx=8)
        ctk.CTkLabel(bar, text=config.SOURCE_NOTE, text_color="gray50",
                     font=ctk.CTkFont(size=11)).pack(side="right", padx=8)

    def _bind_keys(self) -> None:
        self.bind("<Control-o>", lambda _event: self.open_files())
        self.bind("<Control-e>", lambda _event: self.export_current())

    # ------------------------------------------------------------------
    # Statusanzeige
    # ------------------------------------------------------------------
    def set_status(self, text: str, error: bool = False) -> None:
        """Zeigt eine Meldung in der Statusleiste."""
        color = "#d62728" if error else ("gray10", "gray90")
        self.status_label.configure(text=text, text_color=color)
        log = logger.warning if error else logger.info
        log("Status: %s", text)

    def show_empty(self, text: str) -> None:
        """Zeigt in allen Diagrammen einen Hinweis statt Daten."""
        for chart in self.charts.values():
            chart.placeholder(text)
        self.table_view.show(pd.DataFrame({"Hinweis": [text]}))
        self.current_result = None
        self.set_status(text, error=self.data is not None)

    # ------------------------------------------------------------------
    # Laden im Hintergrund
    # ------------------------------------------------------------------
    @safe_callback
    def open_files(self) -> None:
        """Dateidialog öffnen und ausgewählte Dateien laden."""
        files = dialogs.ask_csv_files(self)
        if files:
            self.start_loading(files)

    def load_demo(self) -> None:
        """Lädt die Beispieldaten aus tests/fixtures (offline lauffähig)."""
        self.start_loading(list(config.DEMO_FILES))

    def start_loading(self, files: list[Path]) -> None:
        """Startet den Import im Hintergrund-Thread."""
        if self._future is not None and not self._future.done():
            self.set_status("Es läuft bereits ein Import.")
            return
        for button in self.buttons.values():
            button.configure(state="disabled")
        self.progress.set(0)
        self.set_status(f"Lade {len(files)} Datei(en) …")
        self._future = self._executor.submit(
            load_files, files, config.CHUNK_SIZE,
            lambda share, text: self._progress.put((share, text)),
        )
        self.after(100, self._poll_loading)

    def _poll_loading(self) -> None:
        """Überträgt den Fortschritt aus dem Thread in die Oberfläche."""
        latest = None
        while not self._progress.empty():
            latest = self._progress.get_nowait()
        if latest is not None:
            self.progress.set(latest[0])
            self.set_status(f"Lade … {latest[1]}")
        if self._future is not None and self._future.done():
            for button in self.buttons.values():
                button.configure(state="normal")
            self._finish_loading()
        else:
            self.after(100, self._poll_loading)

    @safe_callback
    def _finish_loading(self) -> None:
        """Übernimmt die geladenen Daten (Fehler werden hier ausgelöst)."""
        self.data, self.dataset = self._future.result()
        self.progress.set(1)
        info = self.dataset
        first = pd.Timestamp(info.first).tz_convert(config.LOCAL_TIMEZONE)
        last = pd.Timestamp(info.last).tz_convert(config.LOCAL_TIMEZONE)
        names = ", ".join(path.name for path in info.files)
        self.files_label.configure(
            text=f"{len(info.files)} Datei(en): {first:%d.%m.%Y} bis "
                 f"{last:%d.%m.%Y}   ({names[:120]})")
        self.filter_panel.set_period(first.date(), last.date())
        if (last - first).days > 3 * 365:
            self.filter_panel.resolution.set("Monat")
        if info.skipped:
            dialogs.show_warning(
                self, "Dateien übersprungen",
                "\n\n".join(info.skipped.values()))
        self.apply_filters()

    # ------------------------------------------------------------------
    # Filtern und Darstellen
    # ------------------------------------------------------------------
    @safe_callback
    def apply_filters(self) -> None:
        """Liest die Filterleiste, filtert und zeichnet den aktiven Tab."""
        if self.data is None:
            self.set_status("Bitte zuerst Daten laden (Strg+O).", True)
            return
        self.settings = self.filter_panel.get_settings()
        self.period = select_period(self.data, self.settings.start,
                                    self.settings.end)
        self.view = apply_filter(self.data, self.settings)
        self._update_trend_years()
        self.dirty = set(TABS)
        self.render_current()
        info = self.dataset
        self.set_status(
            f"{german_number(len(self.period), 0)} Zeilen im Filter · "
            f"{german_number(info.rows, 0)} Zeilen geladen in "
            f"{german_number(info.load_seconds)} s · "
            f"{german_number(info.missing_values, 0)} fehlende Werte")

    def _update_trend_years(self) -> None:
        years = [str(year) for year in yearly_share(self.period).index]
        self.trend_start.configure(values=[ALL_YEARS] + years)
        if self.trend_start.get() not in years:
            self.trend_start.set(ALL_YEARS)

    def _rerender(self, tab: str) -> None:
        self.dirty.add(tab)
        self.render_current()

    @safe_callback
    def render_current(self) -> None:
        """Zeichnet den sichtbaren Tab, falls er veraltet ist."""
        tab = self.tabview.get()
        if self.period is None or tab not in self.dirty:
            return
        renderers = {
            TAB_OVERVIEW: self._render_overview,
            TAB_PRICES: self._render_prices,
            TAB_PROFILE: self._render_profile,
            TAB_TREND: self._render_trend,
            TAB_DATA: self._render_table,
        }
        self.dirty.discard(tab)
        try:
            renderers[tab]()
        except AnalysisError as err:
            if tab in self.charts:
                self.charts[tab].placeholder(str(err))
            raise

    @property
    def threshold(self) -> float:
        """Preis-Schwellwert aus dem Filter (Standard 0 €/MWh)."""
        value = self.settings.price_threshold if self.settings else None
        return config.DEFAULT_PRICE_THRESHOLD if value is None else value

    def _render_overview(self) -> None:
        for child in self.kpi_frame.winfo_children():
            child.destroy()
        for title, value in key_figures(self.period, self.threshold).items():
            tile = ctk.CTkFrame(self.kpi_frame)
            tile.pack(side="left", padx=6, pady=4)
            ctk.CTkLabel(tile, text=title, font=ctk.CTkFont(size=11)).pack(
                padx=12, pady=(6, 0))
            ctk.CTkLabel(tile, text=value, font=ctk.CTkFont(
                size=18, weight="bold")).pack(padx=12, pady=(0, 6))
        if len(self.view) > MAX_PLOT_POINTS:
            raise AnalysisError(
                f"{german_number(len(self.view), 0)} Datenpunkte sind zu "
                "viele für das Diagramm. Bitte eine gröbere Auflösung oder "
                "einen kürzeren Zeitraum wählen.")
        (ax,) = self.overview_chart.reset()
        resolution = self.filter_panel.resolution.get()
        plot_timeseries(
            ax, self.view, list(self.settings.sources),
            title=f"Stromerzeugung je Energieträger (Auflösung: "
                  f"{resolution}) und Anteil erneuerbarer Energien")
        self.overview_chart.draw()

    def _render_prices(self) -> None:
        stats = negative_price_stats(self.period, self.threshold)
        corr = price_vs_renewables(self.period)
        bars_ax, scatter_ax = self.prices_chart.reset()
        plot_bars(bars_ax, stats.table.iloc[:, 0],
                  title=stats.title + " je Jahr", ylabel="Stunden")
        plot_scatter(
            scatter_ax, corr.table["EE-Anteil [%]"],
            corr.table["Preis [€/MWh]"],
            line=(corr.metrics["steigung"], corr.metrics["achsenabschnitt"]),
            title="Je höher der EE-Anteil, desto niedriger der Preis?",
            xlabel="EE-Anteil an der Erzeugung [%]",
            ylabel="Day-Ahead-Preis [€/MWh]", threshold=self.threshold,
        )
        self.prices_chart.draw()
        pearson = corr.metrics["pearson"]
        self.prices_label.configure(text=(
            f"{german_number(stats.metrics['stunden_gesamt'], 0)} Stunden "
            f"unter {german_number(self.threshold)} €/MWh · tiefster Preis "
            f"{german_number(stats.metrics['tiefster_preis'])} €/MWh · "
            f"Pearson r = {german_number(pearson, 2)} "
            f"({describe_correlation(pearson)}), Spearman ρ = "
            f"{german_number(corr.metrics['spearman'], 2)}, n = "
            f"{german_number(corr.metrics['anzahl'], 0)} Stunden. "
            "Korrelation ist keine Kausalität."))

    def _render_profile(self) -> None:
        column = PROFILE_COLUMNS[self.profile_choice.get()]
        pivot = daily_profile(self.period, column)
        heat_ax, line_ax = self.profile_chart.reset()
        options = ({"cmap": "RdBu_r", "center": 0}
                   if column == "price_de_lu" else {})
        plot_heatmap(heat_ax, pivot,
                     title=f"{config.LABELS[column]}: Stunde × Monat",
                     cbar_label=label(column), **options)
        plot_profiles(line_ax, season_profiles(self.period, column),
                      title="Sommer (Jun–Aug) vs. Winter (Dez–Feb)",
                      ylabel=label(column))
        self.profile_chart.draw()

    def _trend_start_year(self) -> int | None:
        value = self.trend_start.get()
        return None if value == ALL_YEARS else int(value)

    def _render_trend(self) -> None:
        result = run_forecast(self.period, self._trend_start_year())
        (ax,) = self.trend_chart.reset()
        plot_trend(ax, result.table, title=result.title)
        self.trend_chart.draw()
        metrics = result.metrics
        self.trend_label.configure(text=(
            f"R² = {german_number(metrics['r2'], 2)} · MAE = "
            f"{german_number(metrics['mae'])} Prozentpunkte · "
            f"{german_number(metrics['steigung'], 2)} Prozentpunkte pro "
            f"Jahr · {config.FORECAST_TARGET_YEAR}: "
            f"{german_number(metrics['prognose'])} %"))

    def _table_result(self, choice: str) -> AnalysisResult:
        builders = {
            "Statistik je Größe": lambda: summary_table(
                self.view,
                list(self.settings.sources) + [
                    "load", "price_de_lu", "renewable_share"]),
            "EE-Anteil je Jahr": lambda: renewable_share(self.period),
            "EE-Anteil je Monat": lambda: renewable_share(self.period,
                                                          "1MS"),
            "Negative Preise je Jahr": lambda: negative_price_stats(
                self.period, self.threshold),
            "Trendfortschreibung": lambda: run_forecast(
                self.period, self._trend_start_year()),
            "Korrelationsmatrix": lambda: AnalysisResult(
                "Korrelationsmatrix (Stundenwerte)",
                correlation_matrix(self.period)),
        }
        return builders[choice]()

    def _render_table(self) -> None:
        self.current_result = None
        result = self._table_result(self.table_choice.get())
        self.table_view.show(result.table)
        self.table_title.configure(text=result.title)
        self.current_result = result

    # ------------------------------------------------------------------
    # Export, Theme, Beenden
    # ------------------------------------------------------------------
    @safe_callback
    def export_current(self) -> None:
        """Exportiert die Tabelle aus dem Daten-Tab als CSV oder Excel."""
        if self.period is None:
            self.set_status("Bitte zuerst Daten laden (Strg+O).", True)
            return
        if self.current_result is None or TAB_DATA in self.dirty:
            self.dirty.discard(TAB_DATA)
            self._render_table()
        result = self.current_result
        default = result.title.split(" (")[0].replace(" ", "_") + ".xlsx"
        path = dialogs.ask_export_path(self, default)
        if path is None:
            return
        export_table(result.table, path)
        print_table(result.table, result.title)
        self.set_status(f"Exportiert: {path}")

    def _toggle_theme(self) -> None:
        mode = "dark" if self.theme_switch.get() else "light"
        ctk.set_appearance_mode(mode)

    def _on_close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
        self.quit()
        self.destroy()


def run(initial_files: list[Path] | None = None) -> None:
    """Startet die Oberfläche."""
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    App(initial_files).mainloop()
