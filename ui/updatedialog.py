"""Окно обновления лаунчера."""

from __future__ import annotations

import tkinter as tk

from iskra import APP_VERSION

from . import theme, widgets


class UpdateDialog(tk.Toplevel):
    def __init__(self, master, app, release) -> None:
        super().__init__(master)
        self.app = app
        self.release = release
        self.title("Обновление — Искра")
        self.configure(bg=theme.BG)
        self.geometry("560x380")
        self.resizable(False, False)
        self.transient(master)
        self._build()
        self.after(80, self._focus)

    def _focus(self) -> None:
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass

    def _build(self) -> None:
        head = tk.Frame(self, bg=theme.BG)
        head.pack(fill="x", padx=24, pady=(20, 0))
        widgets.Badge(head, "обновление", fg=theme.GREEN,
                      bg=theme.mix(theme.BG, theme.GREEN, 0.18), size=9).pack(side="left")

        tk.Label(self, text=f"Доступна версия {self.release.version}", bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(19, "bold"), anchor="w").pack(fill="x", padx=24, pady=(10, 2))
        tk.Label(self, text=f"У тебя установлена {APP_VERSION}. Обновиться можно прямо сейчас — "
                            f"лаунчер скачает новую версию и перезапустится.",
                 bg=theme.BG, fg=theme.MUTED, font=theme.font(9), anchor="w", justify="left",
                 wraplength=500).pack(fill="x", padx=24)

        if self.release.notes:
            card = widgets.Card(self, pad=14)
            card.pack(fill="x", padx=24, pady=(14, 0))
            tk.Label(card.body, text="Что нового", bg=theme.SURFACE, fg=theme.TEXT,
                     font=theme.font(10, "bold"), anchor="w").pack(anchor="w")
            tk.Label(card.body, text=self.release.notes, bg=theme.SURFACE, fg=theme.MUTED,
                     font=theme.font(9), anchor="w", justify="left",
                     wraplength=460).pack(anchor="w", pady=(4, 0))

        self.status = tk.Label(self, text="", bg=theme.BG, fg=theme.DIM, font=theme.font(9),
                               anchor="w")
        self.status.pack(fill="x", padx=24, pady=(12, 0))

        footer = tk.Frame(self, bg=theme.BG)
        footer.pack(fill="x", padx=24, pady=16, side="bottom")
        self.update_button = widgets.Button(footer, "Обновить", self._start, kind="primary",
                                            height=40, font_size=10, width=160)
        self.update_button.pack(side="left")
        widgets.Button(footer, "Позже", self.destroy, kind="subtle", height=40,
                       font_size=9, padx=14).pack(side="right")

    def _start(self) -> None:
        if not self.app.can_self_update():
            self.status.configure(
                text="Эта сборка не установлена как exe — обновление недоступно. "
                     "Скачай новую версию вручную.", fg=theme.YELLOW)
            return
        self.update_button.set_enabled(False)
        self.update_button.set_text("Скачиваю…")
        self.status.configure(text="Загрузка обновления…", fg=theme.MUTED)
        self.app.start_update(self, self.release)

    def set_progress(self, text: str) -> None:
        try:
            self.status.configure(text=text, fg=theme.MUTED)
        except tk.TclError:
            pass

    def fail(self, message: str) -> None:
        try:
            self.status.configure(text=message, fg=theme.RED)
            self.update_button.set_enabled(True)
            self.update_button.set_text("Повторить")
        except tk.TclError:
            pass
