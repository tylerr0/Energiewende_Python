"""Interaktive Plotly-Diagramme für die Web-Oberfläche.

Wie in der Desktop-App nehmen alle Diagrammfunktionen **kwargs entgegen
und reichen sie an Plotly weiter (``fig.update_layout``). So lassen sich
Titel, Höhe oder Achsengrenzen von außen anpassen.

Gestaltungsregeln: eine y-Achse je Diagramm, feste Farbe je
Energieträgergruppe, dezente Gitterlinien, Hover-Infos auf jedem Wert.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from energiewende import config
from energiewende.analysis.statistics import german_number

INK = "#16150f"
INK_2 = "#5b574d"
PAPER = "#f3efe6"
PAPER_2 = "#e9e3d5"
GRID = "#ddd5c4"
AXIS = "#16150f"
MUTED = "#b9b09c"
BLUE = "#257de0"
NAVY = "#1757ac"
ORANGE = "#f47230"
FONT = "IBM Plex Sans, Segoe UI, system-ui, sans-serif"
# Zahlen in Diagrammen in derselben Schrift wie der Text (besser lesbar)
MONO = "IBM Plex Sans, Segoe UI, system-ui, sans-serif"
# Sequenzielle Blau-Skala (hell = wenig, dunkel = viel)
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd",
             "#1757ac", "#0e3d7e"]
# Divergierend: Blau (negativ) - Grau (0) - Rot (positiv)
DIVERGING = [[0.0, "#1757ac"], [0.5, "#e9e3d5"], [1.0, "#c8312f"]]
SEASON_COLORS = {"Sommer": ORANGE, "Winter": BLUE}


def _style(fig: go.Figure, **kwargs) -> go.Figure:
    """Gemeinsames Layout; kwargs überschreiben die Standardwerte."""
    fig.update_layout(
        template="plotly_white",
        font={"family": FONT, "color": INK, "size": 13},
        title={"font": {"size": 15, "family": FONT}, "x": 0.0,
               "xanchor": "left"},
        margin={"l": 10, "r": 40, "t": 70, "b": 50},
        height=420,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel={"font": {"family": MONO}, "bgcolor": INK,
                    "font_color": PAPER, "bordercolor": INK},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0,
                "xanchor": "right", "x": 1.0, "font": {"color": INK_2},
                "traceorder": "normal"},
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="outside",
                     tickcolor=AXIS, tickfont={"color": INK_2,
                                               "family": MONO, "size": 12})
    fig.update_yaxes(gridcolor=GRID, griddash="dot", zeroline=False,
                     showline=False, tickfont={"color": INK_2,
                                               "family": MONO, "size": 12},
                     title_font={"color": INK_2})
    fig.update_layout(**kwargs)
    return fig


def _local_x(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return index.tz_convert(config.LOCAL_TIMEZONE).tz_localize(None)


def _date_ticks(x: pd.DatetimeIndex) -> dict:
    """Deutsche Datumsbeschriftung je nach Zeitspanne (ohne Locale)."""
    if len(x) == 0:
        return {}
    days = (x.max() - x.min()).days
    if days <= 3:
        return {"tickformat": "%H Uhr<br>%d.%m."}
    if days <= 120:
        return {"tickformat": "%d.%m."}
    return {"tickformat": "%m/%Y" if days <= 1100 else "%Y"}


def bars_by_year(values: pd.Series, unit: str, color: str = BLUE,
                 decimals: int = 0, **kwargs) -> go.Figure:
    """Säulen je Jahr; erster und letzter Wert stehen direkt an der Säule.

    Args:
        values: Werte mit dem Jahr als Index.
        unit: Einheit für Hover und Beschriftung, z. B. ``"%"``.
        color: Säulenfarbe (eine Reihe = eine Farbe).
        decimals: Nachkommastellen der Beschriftung.
        **kwargs: An ``fig.update_layout`` (z. B. ``title``, ``height``).
    """
    labels = [str(year) for year in values.index]
    texts = [
        f"{german_number(v, decimals)} {unit}".strip()
        if i in (0, len(values) - 1) else ""
        for i, v in enumerate(values)
    ]
    fig = go.Figure(go.Bar(
        x=labels, y=values.to_numpy(), marker_color=color,
        text=texts, textposition="outside", cliponaxis=False,
        constraintext="none", textfont={"color": INK, "size": 13},
        hovertemplate=f"%{{x}}: %{{y:,.{decimals}f}} {unit}<extra></extra>",
    ))
    fig.update_layout(barcornerradius=4, bargap=0.35)
    return _style(fig, **kwargs)


def stacked_mix(groups: pd.DataFrame, unit_divisor: float = 1_000_000,
                unit: str = "TWh", **kwargs) -> go.Figure:
    """Gestapelte Fläche der Stromerzeugung je Energieträgergruppe.

    Args:
        groups: Ergebnis von ``statistics.group_generation`` (MWh).
        unit_divisor: Umrechnung von MWh in die Anzeigeeinheit.
        unit: Anzeigeeinheit.
        **kwargs: An ``fig.update_layout``.
    """
    fig = go.Figure()
    groups = groups.dropna(how="all")
    x = _local_x(groups.index)
    for name in groups.columns:
        fig.add_trace(go.Scatter(
            x=x, y=groups[name].fillna(0) / unit_divisor, name=name,
            stackgroup="mix", mode="lines",
            line={"width": 0.6, "color": PAPER},
            fillcolor=config.GROUP_COLORS[name],
            hovertemplate=f"{name}: %{{y:,.1f}} {unit}<extra></extra>",
        ))
    fig.update_layout(hovermode="x unified", yaxis_title=unit,
                      xaxis=_date_ticks(x))
    return _style(fig, **kwargs)


def line_chart(frame: pd.DataFrame, unit: str, colors: dict[str, str],
               **kwargs) -> go.Figure:
    """Linien mit Namen direkt am Linienende (bis zu vier Reihen).

    Args:
        frame: Eine Spalte je Linie; Index ist die x-Achse.
        unit: Einheit für die Hover-Anzeige.
        colors: Farbe je Spalte.
        **kwargs: An ``fig.update_layout``.
    """
    fig = go.Figure()
    x = (_local_x(frame.index) if isinstance(frame.index, pd.DatetimeIndex)
         else frame.index)
    for name in frame.columns:
        series = frame[name]
        fig.add_trace(go.Scatter(
            x=x, y=series, name=name, mode="lines",
            line={"width": 2.5, "color": colors.get(name, BLUE)},
            hovertemplate=f"{name}: %{{y:,.1f}} {unit}<extra></extra>",
        ))
        last = series.last_valid_index()
        if last is not None and len(frame.columns) > 1:
            fig.add_annotation(
                x=x[list(frame.index).index(last)], y=series[last],
                text=f"<b>{name}</b>", showarrow=False, xanchor="left",
                xshift=6, font={"color": INK, "size": 12})
    fig.update_layout(hovermode="x unified",
                      showlegend=len(frame.columns) > 1)
    if isinstance(frame.index, pd.DatetimeIndex):
        fig.update_xaxes(**_date_ticks(x))
    return _style(fig, **{"margin": {"l": 10, "r": 80, "t": 80, "b": 50},
                          **kwargs})


def share_bars(shares: pd.Series, **kwargs) -> go.Figure:
    """Waagrechte Balken: Anteil je Energieträgergruppe in Prozent."""
    ordered = shares.sort_values()
    fig = go.Figure(go.Bar(
        x=ordered.to_numpy(), y=list(ordered.index), orientation="h",
        marker_color=[config.GROUP_COLORS[n] for n in ordered.index],
        text=[f"{german_number(v)} %" for v in ordered],
        textposition="outside", cliponaxis=False, textfont={"color": INK},
        hovertemplate="%{y}: %{x:,.1f} %<extra></extra>",
    ))
    fig.update_layout(barcornerradius=4, bargap=0.3,
                      xaxis={"visible": False,
                             "range": [0, ordered.max() * 1.2]})
    return _style(fig, **kwargs)


def scatter_trend(x: pd.Series, y: pd.Series, slope: float,
                  intercept: float, threshold: float = 0.0,
                  max_points: int = 15_000, **kwargs) -> go.Figure:
    """Streudiagramm Preis gegen Ökostrom-Anteil mit Trendgerade.

    Bei vielen Punkten wird eine feste Stichprobe gezeichnet; die
    Kennzahlen im Text beruhen trotzdem auf allen Stunden.
    """
    frame = pd.DataFrame({"x": x.to_numpy(), "y": y.to_numpy()})
    if len(frame) > max_points:
        frame = frame.sample(max_points, random_state=42)
    xs = np.linspace(frame["x"].min(), frame["x"].max(), 50)
    fig = go.Figure()
    fig.add_trace(go.Scattergl(
        x=frame["x"], y=frame["y"], mode="markers", name="Stunden",
        marker={"size": 5, "color": BLUE, "opacity": 0.25},
        hovertemplate=("Ökostrom %{x:.0f} %<br>Preis %{y:.1f} €/MWh"
                       "<extra></extra>"),
    ))
    # Ebenfalls WebGL, sonst läge die Linie unter den WebGL-Punkten
    fig.add_trace(go.Scattergl(
        x=xs, y=slope * xs + intercept, mode="lines", name="Trend",
        line={"color": INK, "width": 3}, hoverinfo="skip",
    ))
    fig.add_hline(y=threshold, line={"color": "#b42324", "dash": "dash",
                                     "width": 1.5},
                  annotation_text=f"{german_number(threshold, 0)} €/MWh",
                  annotation_position="top left",
                  annotation_font_color=INK_2)
    fig.update_layout(xaxis_title="Ökostrom-Anteil [%]",
                      yaxis_title="Börsenstrompreis [€/MWh]")
    return _style(fig, **kwargs)


def heatmap(pivot: pd.DataFrame, unit: str, diverging: bool = False,
            **kwargs) -> go.Figure:
    """Heatmap Stunde (y) × Monat (x).

    Sequenzielle Blau-Skala für Mengen und Anteile, divergierende Skala
    mit Grau bei 0 für Preise (negativ = blau, positiv = rot).
    """
    options = ({"colorscale": DIVERGING, "zmid": 0} if diverging
               else {"colorscale": BLUE_RAMP})
    options["colorbar"] = {"title": unit, "thickness": 12,
                           "outlinewidth": 0,
                           "tickfont": {"family": MONO, "color": INK_2}}
    fig = go.Figure(go.Heatmap(
        z=pivot.to_numpy(), x=list(pivot.columns),
        y=[f"{hour:02d} Uhr" for hour in pivot.index],
        xgap=2, ygap=2,
        hovertemplate=f"%{{x}}, %{{y}}: %{{z:,.1f}} {unit}<extra></extra>",
        **options,
    ))
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)",
                     dtick=3)
    return _style(fig, **{"height": 520, **kwargs})


def trend_chart(table: pd.DataFrame, **kwargs) -> go.Figure:
    """Ist-Werte, lineare Trendlinie und grau hinterlegter Prognosebereich.

    Args:
        table: Ergebnis von ``analysis.forecast.forecast``.
        **kwargs: An ``fig.update_layout``.
    """
    years = table.index.to_numpy()
    fig = go.Figure()
    future = table[table["Prognose"]]
    if not future.empty:
        fig.add_vrect(x0=future.index.min() - 0.5,
                      x1=future.index.max() + 0.5, fillcolor=PAPER_2,
                      line_width=0, layer="below",
                      annotation_text="Trend-Fortschreibung",
                      annotation_position="top left",
                      annotation_font_color=INK_2)
    fig.add_trace(go.Scatter(
        x=years, y=table["Trend [%]"], mode="lines", name="Trend",
        line={"color": INK_2, "dash": "dash", "width": 2},
        hovertemplate="Trend %{x}: %{y:.1f} %<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=years, y=table["Ist [%]"], mode="markers", name="Gemessen",
        marker={"size": 11, "color": "#008a17",
                "line": {"color": PAPER, "width": 2}},
        hovertemplate="%{x}: %{y:.1f} %<extra></extra>",
    ))
    if not future.empty:
        last = future.iloc[-1]
        fig.add_annotation(
            x=future.index[-1], y=last["Trend [%]"],
            text=f"<b>{german_number(last['Trend [%]'], 0)} %</b>",
            showarrow=False, yshift=16, font={"size": 15, "color": INK})
    fig.update_layout(yaxis={"range": [0, 105], "title": "Ökostrom-Anteil "
                             "[%]"}, xaxis={"dtick": 2})
    return _style(fig, **kwargs)


def price_clock(prices: pd.Series, window_start: pd.Timestamp,
                window_end: pd.Timestamp, now: pd.Timestamp | None = None,
                **kwargs) -> go.Figure:
    """Die Strompreis-Uhr: Stundenpreise von heute und morgen.

    Alle Säulen sind zurückhaltend, nur die günstigsten Stunden sind
    tiefschwarz hervorgehoben. Negative Preise stehen in Blau unter der
    Nulllinie. Eine Linie markiert den letzten Messzeitpunkt.

    Args:
        prices: Stundenpreise in €/MWh mit UTC-Index.
        window_start: Beginn des günstigsten Zeitraums (UTC).
        window_end: Ende des günstigsten Zeitraums (UTC).
        now: Zeitpunkt für die Markierung „jetzt“ (UTC) oder ``None``.
        **kwargs: An ``fig.update_layout``.
    """
    cents = prices / 10
    x = _local_x(prices.index)
    best = (prices.index >= window_start) & (prices.index < window_end)
    colors = [INK if is_best else (NAVY if value < 0 else MUTED)
              for is_best, value in zip(best, cents)]
    fig = go.Figure(go.Bar(
        x=x, y=cents.to_numpy(), marker_color=colors,
        marker_line_width=0,
        hovertemplate="%{x|%d.%m. %H:00} Uhr: %{y:,.1f} ct/kWh"
                      "<extra></extra>",
    ))
    middle = x[best][len(x[best]) // 2] if best.any() else None
    if middle is not None:
        fig.add_annotation(
            x=middle, y=float(cents[best].max()), yshift=14,
            text="<b>günstigste Stunden</b>", showarrow=False,
            font={"family": MONO, "size": 12, "color": INK})
    if now is not None and x[0] <= _local_x(pd.DatetimeIndex([now]))[0]:
        marker = _local_x(pd.DatetimeIndex([now]))[0]
        fig.add_vline(x=marker, line={"color": INK, "width": 1.5,
                                      "dash": "dot"})
        fig.add_annotation(x=marker, y=1, yref="paper", text="zuletzt "
                           "gemessen", showarrow=False, xanchor="left",
                           xshift=4, font={"family": MONO, "size": 11,
                                           "color": INK_2})
    midnight = [t for t in x if t.hour == 0]
    for day in midnight[1:]:
        fig.add_vline(x=day - pd.Timedelta(minutes=30),
                      line={"color": INK, "width": 1})
    fig.update_layout(bargap=0.18, yaxis_title="ct/kWh", showlegend=False,
                      xaxis={"tickformat": "%H Uhr<br>%d.%m.",
                             "dtick": 3 * 3_600_000})
    defaults = {"height": 360,
                "margin": {"l": 10, "r": 20, "t": 30, "b": 60}}
    return _style(fig, **{**defaults, **kwargs})


def mix_strip(mix: pd.Series, **kwargs) -> go.Figure:
    """Ein einzelner waagrechter Balken: Strommix in Prozent.

    Die Gruppen stehen in fester Reihenfolge und Farbe. Anteile ab 6 %
    sind direkt im Balken beschriftet, der Rest steht in der Legende.
    """
    fig = go.Figure()
    for name in [n for n in config.GROUP_COLORS if n in mix.index]:
        value = float(mix[name])
        fig.add_trace(go.Bar(
            x=[value], y=[""], orientation="h", name=name,
            marker={"color": config.GROUP_COLORS[name],
                    "line": {"color": PAPER, "width": 2}},
            text=[f"{name} {german_number(value, 0)} %"
                  if value >= 6 else ""],
            textposition="inside", insidetextanchor="start",
            textfont={"family": MONO, "size": 12, "color": "#ffffff"},
            hovertemplate=f"{name}: %{{x:.1f}} %<extra></extra>",
        ))
    fig.update_layout(barmode="stack", xaxis={"visible": False,
                                              "range": [0, 100]},
                      yaxis={"visible": False}, bargap=0)
    defaults = {"height": 120,
                "margin": {"l": 0, "r": 0, "t": 36, "b": 0}}
    return _style(fig, **{**defaults, **kwargs})
