"""Окно «игра упала»: причина человеческим языком и готовый отчёт."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from iskra import crash as crash_mod
from iskra.util import open_in_explorer

from . import theme, widgets


class CrashDialog(tk.Toplevel):
    def __init__(self, master, app, instance, account, diagnosis, exit_code) -> None:
        super().__init__(master)
        self.app = app
        self.instance = instance
        self.account = account
        self.diagnosis = diagnosis
        self.exit_code = exit_code
        self.title("Игра упала — Искра")
        self.configure(bg=theme.BG)
        self.geometry("720x560")
        self.minsize(640, 480)
        self.transient(master)
        self.resizable(True, True)
        self._build()
        self.after(80, self._focus)

    def _focus(self) -> None:
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass

    # --- интерфейс ----------------------------------------------------------
    def _build(self) -> None:
        head = tk.Frame(self, bg=theme.BG)
        head.pack(fill="x", padx=24, pady=(20, 0))
        widgets.Badge(head, "краш", fg=theme.RED, bg=theme.mix(theme.BG, theme.RED, 0.18),
                      size=9).pack(side="left")
        tk.Label(head, text=self.instance.name, bg=theme.BG, fg=theme.DIM,
                 font=theme.font(9)).pack(side="right")

        tk.Label(self, text=self.diagnosis.title, bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(19, "bold"), anchor="w", justify="left",
                 wraplength=660).pack(fill="x", padx=24, pady=(10, 4))
        tk.Label(self, text=self.diagnosis.cause, bg=theme.BG, fg=theme.MUTED,
                 font=theme.font(10), anchor="w", justify="left",
                 wraplength=660).pack(fill="x", padx=24)

        steps_card = widgets.Card(self, pad=16)
        steps_card.pack(fill="x", padx=24, pady=(14, 0))
        tk.Label(steps_card.body, text="Что сделать", bg=theme.SURFACE, fg=theme.TEXT,
                 font=theme.font(10, "bold"), anchor="w").pack(anchor="w")
        for index, step in enumerate(self.diagnosis.steps, 1):
            row = tk.Frame(steps_card.body, bg=theme.SURFACE)
            row.pack(fill="x", pady=(4, 0))
            tk.Label(row, text=f"{index}.", bg=theme.SURFACE, fg=theme.ACCENT,
                     font=theme.font(9, "bold"), width=3, anchor="nw").pack(side="left")
            tk.Label(row, text=step, bg=theme.SURFACE, fg=theme.TEXT, font=theme.font(9),
                     anchor="w", justify="left", wraplength=590).pack(side="left", fill="x")

        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=24, pady=(14, 0))
        tk.Label(body, text="Технические детали", bg=theme.BG, fg=theme.DIM,
                 font=theme.font(8)).pack(anchor="w")
        text = tk.Text(body, bg=theme.mix(theme.BG, theme.TEXT, 0.04), fg=theme.MUTED,
                       bd=0, highlightthickness=0, font=theme.mono(8), wrap="word",
                       height=6, padx=10, pady=8)
        text.insert("1.0", (self.diagnosis.detail or "нет данных") + "\n\n"
                           f"Код выхода: {self.exit_code}")
        text.configure(state="disabled")
        text.pack(fill="both", expand=True)

        footer = tk.Frame(self, bg=theme.BG)
        footer.pack(fill="x", padx=24, pady=16)
        widgets.Button(footer, "Скопировать отчёт", self._copy_report, kind="primary",
                       height=38, font_size=10, width=180).pack(side="left")
        widgets.Button(footer, "Открыть журнал",
                       lambda: open_in_explorer(Path(self.instance.game_dir) / "logs"),
                       kind="ghost", height=38, font_size=9, padx=14).pack(side="left", padx=8)
        widgets.Button(footer, "Закрыть", self.destroy, kind="subtle",
                       height=38, font_size=9, padx=14).pack(side="right")

    # --- действия ------------------------------------------------------------
    def _copy_report(self) -> None:
        text = crash_mod.report(self.instance, self.account, self.diagnosis, self.exit_code)
        self.clipboard_clear()
        self.clipboard_append(text)
        self.app.log("Отчёт о краше скопирован в буфер", "ok")
        try:
            self.destroy()
        except tk.TclError:
            pass
