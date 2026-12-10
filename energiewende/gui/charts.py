"""Plotfunktionen und die Einbettung von Matplotlib in CustomTkinter.

Hier steckt das Pflichtkonstrukt **kwargs: Jede Plotfunktion nimmt
beliebige Schlüsselwort-Argumente entgegen und reicht sie an Matplotlib
bzw. Seaborn weiter. So kann die GUI Titel, Farben oder Achsengrenzen
setzen, ohne dass für jede Option ein eigener Parameter nötig ist.

Die Plotfunktionen zeichnen nur auf eine übergebene Achse und sind
dadurch auch ohne Fenster testbar.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import customtkinter as ctk
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib import dates as mdates
from matplotlib.axes import Axes
from matplotlib.backends.backend_tkagg import (
    FigureCanvasTkAgg,
    NavigationToolbar2Tk,
)
from matplotlib.figure import Figure

from energiewende import config

MAX_SCATTER_POINTS = 20_000


def _apply_title(ax: Axes, kwargs: dict, default: str) -> None:
    """Setzt den Titel aus kwargs (oder den Standardtitel)."""
    ax.set_title(kwargs.pop("title", default), fontsize=11, loc="left")


def _local_index(data: pd.DataFrame) -> pd.DatetimeIndex:
    """Zeitindex in deutscher Ortszeit ohne Zeitzone (für die x-Achse)."""
    return data.index.tz_convert(config.LOCAL_TIMEZONE).tz_localize(None)


def german_date_axis(ax: Axes, index: pd.DatetimeIndex) -> None:
    """Beschriftet die x-Achse mit deutschem Datumsformat.

    Das Format richtet sich nach der Länge des Zeitraums: Tage bei kurzen,
    Monate bei mittleren und Jahre bei langen Zeiträumen.
    """
    if len(index) < 2:
        return
    days = (index.max() - index.min()).days
    formats = [(62, "%d.%m.%y"), (3 * 366, "%m.%Y")]
    pattern = next((fmt for limit, fmt in formats if days <= limit), "%Y")
    ax.xaxis.set_major_formatter(mdates.DateFormatter(pattern))


def add_source_note(figure: Figure) -> None:
    """Schreibt den Quellenhinweis unten rechts in die Abbildung."""
    figure.text(0.99, 0.01, config.SOURCE_NOTE, ha="right", va="bottom",
                fontsize=7, color="#666666")


def show_placeholder(ax: Axes, text: str) -> None:
    """Zeigt statt eines Diagramms einen Hinweistext an."""
    ax.clear()
    ax.set_axis_off()
    ax.text(0.5, 0.5, text, ha="center", va="center", wrap=True,
            fontsize=11, color="#555555", transform=ax.transAxes)


def plot_timeseries(ax: Axes, data: pd.DataFrame, sources: list[str],
                    **kwargs) -> Axes | None:
    """Gestapelte Fläche der Erzeugung je Träger plus Linie EE-Anteil (F1).

    Args:
        ax: Zielachse.
        data: Gefilterter DataFrame (beliebige Auflösung).
        sources: Anzuzeigende Energieträger.
        **kwargs: Wird an ``ax.stackplot`` weitergereicht, z. B.
            ``alpha=0.8``; ``title`` setzt den Titel.

    Returns:
        Die zweite y-Achse mit dem EE-Anteil (oder ``None``).
    """
    _apply_title(ax, kwargs, "Stromerzeugung nach Energieträger")
    shown = [s for s in sources if s in data and data[s].notna().any()]
    x = _local_index(data)
    if shown:
        ax.stackplot(
            x,
            [data[s].fillna(0) / 1000 for s in shown],
            labels=[config.LABELS[s] for s in shown],
            colors=[config.COLORS[s] for s in shown],
            **{"alpha": 0.85, "linewidth": 0, **kwargs},
        )
    ax.set_ylabel("Erzeugung [GWh je Intervall]")
    ax.margins(x=0)
    german_date_axis(ax, x)
    ax.legend(loc="upper left", fontsize=7, ncol=3, framealpha=0.8)
    if "renewable_share" not in data:
        return None
    share_ax = ax.twinx()
    share_ax.plot(x, data["renewable_share"], color="black", linewidth=1.2,
                  label="EE-Anteil")
    share_ax.set_ylabel("EE-Anteil [%]")
    share_ax.set_ylim(0, 100)
    share_ax.legend(loc="upper right", fontsize=7)
    return share_ax


def plot_bars(ax: Axes, values: pd.Series, **kwargs) -> None:
    """Balkendiagramm, z. B. Stunden mit negativem Preis je Jahr (F2).

    Args:
        ax: Zielachse.
        values: Werte mit den Beschriftungen als Index.
        **kwargs: An ``ax.bar`` (z. B. ``color``); dazu ``title`` und
            ``ylabel``.
    """
    _apply_title(ax, kwargs, "")
    ax.set_ylabel(kwargs.pop("ylabel", ""))
    labels = [str(label) for label in values.index]
    bars = ax.bar(labels, values.to_numpy(),
                  **{"color": config.COLORS["price_de_lu"], **kwargs})
    ax.bar_label(bars, fmt="%d", fontsize=7)
    ax.tick_params(axis="x", rotation=45)


def plot_scatter(ax: Axes, x: pd.Series, y: pd.Series,
                 line: tuple[float, float] | None = None,
                 **kwargs) -> None:
    """Streudiagramm mit optionaler Regressionsgerade (F2).

    Bei sehr vielen Punkten wird eine feste Zufallsstichprobe gezeichnet,
    damit die Oberfläche flüssig bleibt (die Kennzahlen nutzen trotzdem
    alle Punkte).

    Args:
        ax: Zielachse.
        x: Werte der x-Achse.
        y: Werte der y-Achse.
        line: ``(Steigung, Achsenabschnitt)`` der Regressionsgeraden.
        **kwargs: An ``seaborn.scatterplot``; dazu ``title``, ``xlabel``,
            ``ylabel`` und ``threshold`` (waagrechte Linie).
    """
    _apply_title(ax, kwargs, "")
    xlabel = kwargs.pop("xlabel", "")
    ylabel = kwargs.pop("ylabel", "")
    threshold = kwargs.pop("threshold", None)
    frame = pd.DataFrame({"x": x.to_numpy(), "y": y.to_numpy()})
    if len(frame) > MAX_SCATTER_POINTS:
        frame = frame.sample(MAX_SCATTER_POINTS, random_state=42)
    sns.scatterplot(data=frame, x="x", y="y", ax=ax,
                    **{"s": 6, "alpha": 0.3, "linewidth": 0, **kwargs})
    # seaborn setzt eigene Achsentitel, deshalb erst danach beschriften
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if line is not None:
        xs = np.linspace(frame["x"].min(), frame["x"].max(), 50)
        ax.plot(xs, line[0] * xs + line[1], color="black", linewidth=1.5,
                label="Regressionsgerade")
        ax.legend(loc="upper right", fontsize=7)
    if threshold is not None:
        ax.axhline(threshold, color=config.COLORS["price_de_lu"],
                   linestyle="--", linewidth=1)


def plot_heatmap(ax: Axes, matrix: pd.DataFrame, **kwargs) -> None:
    """Heatmap, z. B. Stunde × Monat (F3) oder Korrelationsmatrix.

    Args:
        ax: Zielachse.
        matrix: Werte als DataFrame (Zeilen = y, Spalten = x).
        **kwargs: An ``seaborn.heatmap`` (z. B. ``cmap``, ``center``,
            ``annot``); dazu ``title`` und ``cbar_label``.
    """
    _apply_title(ax, kwargs, "")
    cbar_label = kwargs.pop("cbar_label", "")
    options = {"cmap": "viridis", "cbar_kws": {"label": cbar_label}}
    sns.heatmap(matrix, ax=ax, **{**options, **kwargs})
    ax.set_ylabel(matrix.index.name or "")


def plot_profiles(ax: Axes, profiles: pd.DataFrame, **kwargs) -> None:
    """Tagesverlauf als Linien, z. B. Sommer gegen Winter (F3).

    Args:
        ax: Zielachse.
        profiles: Index Stunde, eine Spalte je Linie.
        **kwargs: An ``ax.plot``; dazu ``title`` und ``ylabel``.
    """
    _apply_title(ax, kwargs, "Durchschnittlicher Tagesverlauf")
    ax.set_ylabel(kwargs.pop("ylabel", ""))
    colors = {"Sommer": "#f2a218", "Winter": "#1f77b4"}
    for column in profiles.columns:
        ax.plot(profiles.index, profiles[column], label=column,
                **{"color": colors.get(column), "linewidth": 2, **kwargs})
    ax.set_xlabel("Stunde (Ortszeit)")
    ax.set_xticks(range(0, 24, 3))
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)


def plot_trend(ax: Axes, table: pd.DataFrame, **kwargs) -> None:
    """Jahreswerte, Regressionsgerade und Prognosebereich (F4).

    Args:
        ax: Zielachse.
        table: Ergebnis von ``analysis.forecast.forecast`` mit den Spalten
            ``Ist [%]``, ``Trend [%]`` und ``Prognose``.
        **kwargs: An die Trendlinie (``ax.plot``); dazu ``title``.
    """
    _apply_title(ax, kwargs, "Anteil erneuerbarer Energien: Trend")
    years = table.index.to_numpy()
    ax.scatter(years, table["Ist [%]"], color=config.COLORS[
        "renewable_share"], zorder=3, label="Ist-Werte")
    ax.plot(years, table["Trend [%]"],
            **{"color": "black", "linestyle": "--", "linewidth": 1.5,
               "label": "Lineare Trendfortschreibung", **kwargs})
    future = table[table["Prognose"]]
    if not future.empty:
        ax.axvspan(future.index.min() - 0.5, future.index.max() + 0.5,
                   color="#dddddd", alpha=0.5, label="Prognosebereich")
        last = future.iloc[-1]
        ax.annotate(f"{last['Trend [%]']:.0f} %".replace(".", ","),
                    (future.index[-1], last["Trend [%]"]),
                    textcoords="offset points", xytext=(-10, 8),
                    fontsize=10, fontweight="bold")
    ax.set_ylim(0, 105)
    ax.set_ylabel("EE-Anteil an der Erzeugung [%]")
    ax.set_xlabel("Jahr")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper left", fontsize=8)


class ChartFrame(ctk.CTkFrame):
    """Rahmen mit einer Matplotlib-Abbildung und Navigationsleiste.

    Die Abbildung wird bei jedem Neuzeichnen geleert und wiederverwendet
    (``figure.clear()`` + ``draw_idle()``), statt neue Abbildungen
    anzulegen. Das verhindert Speicherlecks beim häufigen Filtern.
    """

    def __init__(self, master, rows: int = 1, cols: int = 1,
                 **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.rows, self.cols = rows, cols
        self.figure = Figure(figsize=(8, 5), dpi=100,
                             layout="constrained")
        # Unten Platz für die Quellenzeile lassen
        self.figure.get_layout_engine().set(rect=(0, 0.035, 1, 0.965))
        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        toolbar = NavigationToolbar2Tk(self.canvas, self,
                                       pack_toolbar=False)
        toolbar.update()
        toolbar.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.axes: list[Axes] = []
        self.reset()

    def reset(self) -> list[Axes]:
        """Leert die Abbildung und legt die Achsen neu an."""
        self.figure.clear()
        self.axes = [
            self.figure.add_subplot(self.rows, self.cols, i + 1)
            for i in range(self.rows * self.cols)
        ]
        return self.axes

    def placeholder(self, text: str) -> None:
        """Zeigt einen Hinweistext statt der Diagramme."""
        self.figure.clear()
        show_placeholder(self.figure.add_subplot(1, 1, 1), text)
        self.canvas.draw_idle()

    def draw(self) -> None:
        """Ergänzt die Quellenzeile und zeichnet neu."""
        add_source_note(self.figure)
        self.canvas.draw_idle()
