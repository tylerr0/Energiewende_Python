"""Filterleiste: Zeitraum, Energieträger, Auflösung und Preis-Schwellwert.

Alle Eingaben erfolgen über die Tastatur (Eingabefelder, Enter = Anwenden).
Die Prüfung der Eingaben übernimmt ``energiewende.data.filters``; die
Filterleiste markiert nur das fehlerhafte Feld rot und zeigt den Hinweis.

Verantwortlich: Rolle 3 (GUI & Visualisierung)
"""

from collections.abc import Callable
from datetime import date

import customtkinter as ctk

from energiewende import config
from energiewende.data.filters import build_filter_settings
from energiewende.data.models import FilterSettings

ERROR_COLOR = "#d62728"


class FilterPanel(ctk.CTkScrollableFrame):
    """Linke Filterleiste des Hauptfensters.

    Args:
        master: Elternelement.
        on_apply: Wird bei Klick auf „Anwenden“ oder Enter aufgerufen.
    """

    def __init__(self, master, on_apply: Callable[[], None],
                 **kwargs) -> None:
        super().__init__(master, width=290, **kwargs)
        self.on_apply = on_apply
        self.entries: dict[str, ctk.CTkEntry] = {}
        self.hints: dict[str, ctk.CTkLabel] = {}
        self.source_vars: dict[str, ctk.BooleanVar] = {}
        self._default_border = None
        row = self._build_period(0)
        row = self._build_sources(row, "Erneuerbar",
                                  config.RENEWABLE_SOURCES)
        row = self._build_sources(row, "Konventionell",
                                  config.CONVENTIONAL_SOURCES)
        row = self._build_options(row)
        ctk.CTkButton(self, text="Anwenden (Enter)",
                      command=self.on_apply).grid(
            row=row, column=0, columnspan=2, sticky="ew", padx=8,
            pady=(14, 8))

    # ------------------------------------------------------------------
    # Aufbau
    # ------------------------------------------------------------------
    def _heading(self, row: int, text: str) -> int:
        ctk.CTkLabel(self, text=text, font=ctk.CTkFont(weight="bold")
                     ).grid(row=row, column=0, columnspan=2, sticky="w",
                            padx=8, pady=(12, 2))
        return row + 1

    def _entry(self, row: int, name: str, label: str,
               placeholder: str) -> int:
        """Beschriftetes Eingabefeld mit Hinweiszeile darunter."""
        ctk.CTkLabel(self, text=label).grid(row=row, column=0, sticky="w",
                                            padx=8)
        entry = ctk.CTkEntry(self, placeholder_text=placeholder, width=120)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=2)
        entry.bind("<Return>", lambda _event: self.on_apply())
        hint = ctk.CTkLabel(self, text="", text_color=ERROR_COLOR,
                            font=ctk.CTkFont(size=11), wraplength=230,
                            justify="left")
        hint.grid(row=row + 1, column=0, columnspan=2, sticky="w", padx=8)
        self.entries[name] = entry
        self.hints[name] = hint
        if self._default_border is None:
            self._default_border = entry.cget("border_color")
        return row + 2

    def _build_period(self, row: int) -> int:
        row = self._heading(row, "Zeitraum")
        row = self._entry(row, "start", "Von", "TT.MM.JJJJ")
        return self._entry(row, "end", "Bis", "TT.MM.JJJJ")

    def _build_sources(self, row: int, title: str,
                       sources: tuple[str, ...]) -> int:
        """Checkboxen einer Gruppe plus „alle an/aus“."""
        row = self._heading(row, title)
        group_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            self, text="alle an/aus", variable=group_var,
            command=lambda: self._toggle_group(sources, group_var.get()),
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=8,
               pady=2)
        row += 1
        for source in sources:
            var = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(self, text=config.LABELS[source],
                            variable=var).grid(
                row=row, column=0, columnspan=2, sticky="w", padx=24,
                pady=1)
            self.source_vars[source] = var
            row += 1
        return row

    def _build_options(self, row: int) -> int:
        row = self._heading(row, "Darstellung")
        ctk.CTkLabel(self, text="Auflösung").grid(
            row=row, column=0, sticky="w", padx=8)
        self.resolution = ctk.CTkOptionMenu(
            self, values=list(config.RESOLUTIONS), width=120
        )
        self.resolution.set(config.DEFAULT_RESOLUTION)
        self.resolution.grid(row=row, column=1, sticky="ew", padx=8,
                             pady=2)
        row += 1
        self.hints["sources"] = ctk.CTkLabel(
            self, text="", text_color=ERROR_COLOR,
            font=ctk.CTkFont(size=11))
        self.hints["sources"].grid(row=row, column=0, columnspan=2,
                                   sticky="w", padx=8)
        row += 1
        row = self._heading(row, "Preisanalyse")
        row = self._entry(row, "threshold", "Schwellwert €/MWh", "0")
        self.entries["threshold"].insert(0, "0")
        return row

    def _toggle_group(self, sources: tuple[str, ...], state: bool) -> None:
        for source in sources:
            self.source_vars[source].set(state)

    # ------------------------------------------------------------------
    # Lesen und Fehleranzeige
    # ------------------------------------------------------------------
    def selected_sources(self) -> tuple[str, ...]:
        """Aktuell angehakte Energieträger."""
        return tuple(
            source for source, var in self.source_vars.items() if var.get()
        )

    def get_settings(self) -> FilterSettings:
        """Liest und prüft alle Eingaben.

        Raises:
            InvalidInputError: Eine Eingabe ist ungültig; ``field`` nennt
                das betroffene Feld.
        """
        self.clear_errors()
        return build_filter_settings(
            self.entries["start"].get(),
            self.entries["end"].get(),
            self.selected_sources(),
            self.resolution.get(),
            self.entries["threshold"].get(),
        )

    def mark_error(self, field: str | None, message: str) -> None:
        """Markiert ein Feld rot und zeigt den Hinweis darunter."""
        if field in self.entries:
            self.entries[field].configure(border_color=ERROR_COLOR)
        hint = self.hints.get(field or "", self.hints["sources"])
        hint.configure(text=message)

    def clear_errors(self) -> None:
        """Entfernt alle Fehlermarkierungen."""
        for entry in self.entries.values():
            entry.configure(border_color=self._default_border)
        for hint in self.hints.values():
            hint.configure(text="")

    def set_period(self, start: date, end: date) -> None:
        """Trägt einen Zeitraum in die Datumsfelder ein."""
        for name, value in (("start", start), ("end", end)):
            self.entries[name].delete(0, "end")
            self.entries[name].insert(0, f"{value:%d.%m.%Y}")
