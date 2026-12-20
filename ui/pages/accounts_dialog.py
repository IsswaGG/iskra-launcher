"""Окно «Аккаунты» — управление никами, как окно «Моды» на вкладке «Играть»."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from .. import theme, widgets


class AccountsDialog(tk.Toplevel):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.app = app
        self.service = app.service
        self._toast_window = None
        self.title("Аккаунты")
        self.configure(bg=theme.BG)
        self.geometry("560x640")
        self.minsize(500, 540)
        self.transient(app)
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self._build()
        self.refresh()
        self.bind("<Escape>", lambda _e=None: self.destroy())
        self.after(60, self._center)

    def _center(self) -> None:
        try:
            self.update_idletasks()
            x = self.app.winfo_rootx() + (self.app.winfo_width() - self.winfo_width()) // 2
            y = self.app.winfo_rooty() + (self.app.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            pass

    def _build(self) -> None:
        head = tk.Frame(self, bg=theme.BG)
        head.pack(fill="x", padx=20, pady=(16, 0))
        tk.Label(head, text="Аккаунты", bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(17, "bold")).pack(side="left")
        widgets.Button(head, "Готово", self.destroy, kind="subtle",
                       height=32, font_size=9).pack(side="right")

        tk.Label(self, text="Локальные ники для игры. Выбери активный, добавь новый или смени режим.",
                 bg=theme.BG, fg=theme.DIM, font=theme.font(9), anchor="w",
                 justify="left", wraplength=500).pack(fill="x", padx=20, pady=(4, 10))

        footer = tk.Frame(self, bg=theme.BG)
        footer.pack(side="bottom", fill="x", padx=20, pady=(6, 14))

        add_row = tk.Frame(footer, bg=theme.BG)
        add_row.pack(fill="x", pady=(0, 8))
        self.nick_entry = widgets.Entry(add_row, width=22, placeholder="Новый ник")
        self.nick_entry.pack(side="left", fill="x", expand=True)
        widgets.Button(add_row, "Добавить", self._add_account, kind="ghost",
                       height=32, font_size=9).pack(side="left", padx=(8, 0))

        rename_row = tk.Frame(footer, bg=theme.BG)
        rename_row.pack(fill="x", pady=(0, 8))
        self.rename_entry = widgets.Entry(rename_row, width=22)
        self.rename_entry.pack(side="left", fill="x", expand=True)
        widgets.Button(rename_row, "Переименовать", self._rename_account, kind="subtle",
                       height=32, font_size=9).pack(side="left", padx=(8, 0))

        mode_row = tk.Frame(footer, bg=theme.BG)
        mode_row.pack(fill="x", pady=(0, 6))
        self.unrestricted_var = tk.BooleanVar(value=False)
        self.mode_button = widgets.Button(mode_row, "Снять ограничения", self._toggle_nick_mode,
                                          kind="subtle", height=32, font_size=9, padx=12)
        self.mode_button.pack(side="left")
        self.hint = tk.Label(footer, text="", bg=theme.BG, fg=theme.DIM, font=theme.font(8),
                             anchor="w", justify="left", wraplength=500)
        self.hint.pack(fill="x", pady=(2, 8))

        delete_row = tk.Frame(footer, bg=theme.BG)
        delete_row.pack(fill="x")
        widgets.Button(delete_row, "Удалить выбранный", self._remove_account, kind="danger",
                       height=30, font_size=9).pack(side="left")

        self.list = widgets.ScrollFrame(self, bg=theme.BG)
        self.list.pack(fill="both", expand=True, padx=14, pady=(0, 4))

    # --- данные ------------------------------------------------------------
    def refresh(self) -> None:
        for child in self.list.body.winfo_children():
            child.destroy()
        accounts = self.service.accounts.all()
        current = self.service.accounts.current()
        if not accounts:
            tk.Label(self.list.body, text="Аккаунтов пока нет — добавь ник ниже.",
                     bg=theme.BG, fg=theme.DIM, font=theme.font(9), anchor="w").pack(
                anchor="w", padx=8, pady=14)
        for item in accounts:
            selected = bool(current is not None and current.get("uuid") == item.get("uuid"))
            self._row(item, selected)
        if current is not None:
            self.unrestricted_var.set(bool(current.get("unrestricted")))
            self.rename_entry.set(str(current.get("name") or ""))
        self._sync_mode()

    def _row(self, item: dict, selected: bool) -> None:
        fill = theme.mix(theme.SURFACE_HI, theme.ACCENT, 0.16) if selected else theme.SURFACE
        card = tk.Frame(self.list.body, bg=fill, highlightthickness=1,
                        highlightbackground=theme.ACCENT if selected else theme.BORDER,
                        cursor="hand2")
        card.pack(fill="x", pady=3, padx=4)
        inner = tk.Frame(card, bg=fill)
        inner.pack(fill="x", padx=10, pady=8)

        avatar = tk.Label(inner, text=str(item.get("name") or "?")[:1].upper(), width=3,
                          bg=theme.ACCENT if selected else theme.SURFACE_PRESS,
                          fg=theme.ACCENT_TEXT if selected else theme.TEXT,
                          font=theme.font(12, "bold"))
        avatar.pack(side="left", ipady=4)

        text = tk.Frame(inner, bg=fill)
        text.pack(side="left", padx=(10, 0))
        tk.Label(text, text=str(item.get("name") or ""), bg=fill, fg=theme.TEXT,
                 font=theme.font(11, "bold"), anchor="w").pack(anchor="w")
        caption = "локальный аккаунт"
        if item.get("unrestricted"):
            caption = "без ограничений"
        tk.Label(text, text=caption, bg=fill,
                 fg=theme.GREEN if item.get("unrestricted") else theme.DIM,
                 font=theme.font(8), anchor="w").pack(anchor="w")

        if selected:
            widgets.Badge(inner, "выбран", fg=theme.ACCENT_TEXT, bg=theme.ACCENT,
                          size=8).pack(side="right")

        def choose(_event=None, uid=str(item.get("uuid") or "")) -> None:
            if not uid:
                return
            self.service.accounts.select(uid)
            self.refresh()
            self.app.refresh_ui()

        for widget in (card, inner, avatar, text):
            widget.bind("<Button-1>", choose)
        for child in text.winfo_children():
            child.bind("<Button-1>", choose)

    def _sync_mode(self) -> None:
        if getattr(self, "mode_button", None) is None:
            return
        free = bool(self.unrestricted_var.get())
        self.mode_button.set_text("Вернуть ограничения" if free else "Снять ограничения")
        self.mode_button.set_kind("success" if free else "subtle")
        if getattr(self, "hint", None) is not None:
            self.hint.configure(
                text=("Ограничения сняты: разрешены любые символы. Такой ник могут отклонить на серверах."
                      if free else
                      "Ник: 3–16 символов, только a–z, 0–9 и _. Такой ник примет большинство серверов."))

    # --- действия -----------------------------------------------------------
    def _add_account(self) -> None:
        from iskra.accounts import AccountError

        try:
            account = self.service.accounts.add(
                self.nick_entry.get(), unrestricted=bool(self.unrestricted_var.get()))
        except AccountError as exc:
            messagebox.showwarning("Аккаунт", str(exc), parent=self)
            return
        self.nick_entry.set("")
        self.refresh()
        self.app.refresh_ui()
        self.app.log(f"Аккаунт {account['name']} добавлен", "ok")
        self._toast(f"Аккаунт {account['name']} добавлен")

    def _rename_account(self) -> None:
        from iskra.accounts import AccountError

        current = self.service.accounts.current()
        if current is None:
            return
        new_name = self.rename_entry.get().strip()
        if not new_name or new_name == current.get("name"):
            return
        try:
            self.service.accounts.rename(current["uuid"], new_name,
                                         unrestricted=bool(current.get("unrestricted")))
        except AccountError as exc:
            messagebox.showwarning("Аккаунт", str(exc), parent=self)
            return
        self.refresh()
        self.app.refresh_ui()
        self.app.log(f"Аккаунт переименован в {new_name}", "ok")

    def _remove_account(self) -> None:
        current = self.service.accounts.current()
        if current is None:
            return
        if not messagebox.askyesno("Аккаунт", f"Удалить аккаунт {current['name']}?", parent=self):
            return
        self.service.accounts.remove(current["uuid"])
        self.refresh()
        self.app.refresh_ui()

    def _toggle_nick_mode(self) -> None:
        free = not bool(self.unrestricted_var.get())
        self.unrestricted_var.set(free)
        self._sync_mode()
        current = self.service.accounts.current()
        if current is not None:
            self.service.accounts.set_unrestricted(current["uuid"], free)
            self.refresh()
            self.app.refresh_ui()
        self._toast("Такой ник могут отклонить на серверах" if free
                    else "Вернулись безопасные символы: ники примет большинство серверов")

    def _toast(self, text: str) -> None:
        try:
            if self._toast_window is not None and self._toast_window.winfo_exists():
                self._toast_window.destroy()
        except Exception:  # noqa: BLE001
            pass
        dark = theme.is_dark(theme.BG)
        bg = "#f2f3f7" if dark else "#20222b"
        fg = "#1b1d26" if dark else "#f2f3f7"
        frame = tk.Frame(self, bg=bg, padx=16, pady=10)
        label = tk.Label(frame, text=text, bg=bg, fg=fg, font=theme.font(9),
                         justify="left", wraplength=360)
        label.pack()
        frame.place(relx=0.5, rely=0.06, anchor="n")
        frame.bind("<Button-1>", lambda _e=None: frame.destroy())
        label.bind("<Button-1>", lambda _e=None: frame.destroy())
        self._toast_window = frame
        self.after(4200, lambda: frame.destroy() if frame.winfo_exists() else None)
