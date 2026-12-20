"""Установка модов с Modrinth: нативный интерфейс (вариант Б).

Поиск, категории, карточки, установка одной кнопкой вместе с обязательными
зависимостями; опциональные зависимости показываются, но не ставятся.
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox

from iskra import modrinth
from iskra.naming import short_version

from .. import theme, widgets

TABS = (
    ("Все", None),
    ("База", ["adventure", "decoration", "worldgen"]),
    ("Оптимизация", ["optimization"]),
    ("Графика и QoL", ["graphics", "utility"]),
)


def _hit_compatible(hit: dict, mc_version: str, loader: str) -> bool:
    versions = [str(item) for item in (hit.get("versions") or [])]
    categories = [str(item).lower() for item in (hit.get("categories") or [])]
    if versions and mc_version not in versions:
        return False
    if loader and loader != "vanilla" and categories and loader not in categories:
        return False
    return True


class ModrinthDialog(tk.Toplevel):
    def __init__(self, parent, app, instance, on_installed=None) -> None:
        super().__init__(parent)
        self.app = app
        self.instance = instance
        self.on_installed = on_installed
        self.tab = tk.StringVar(value="Все")
        self.hits: list[dict] = []
        self.busy = False
        self.title("Modrinth — моды")
        self.configure(bg=theme.BG)
        self.geometry("900x620")
        self.minsize(760, 480)
        self.transient(parent)
        self._build()
        self.bind("<Escape>", lambda _e=None: self.destroy())
        self.after(120, self._search)

    # --- интерфейс -----------------------------------------------------
    def _build(self) -> None:
        header = tk.Frame(self, bg=theme.BG)
        header.pack(fill="x", padx=20, pady=(16, 4))
        tk.Label(header, text="Modrinth", bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(17, "bold")).pack(side="left")
        loader = "Vanilla" if self.instance.loader == "vanilla" else self.instance.loader.title()
        tk.Label(header, text=f"   {short_version(self.instance.mc_version)} · {loader}",
                 bg=theme.BG, fg=theme.DIM, font=theme.font(9)).pack(side="left")

        search = tk.Frame(self, bg=theme.BG)
        search.pack(fill="x", padx=20, pady=(6, 2))
        self.query = widgets.Entry(search, width=40)
        self.query.pack(side="left", fill="x", expand=True)
        self.query.bind_return(self._search)
        widgets.Button(search, "Найти", self._search, kind="primary",
                       height=34, font_size=9).pack(side="left", padx=(6, 0))

        tabs = tk.Frame(self, bg=theme.BG)
        tabs.pack(fill="x", padx=20, pady=(10, 2))
        for title, _cats in TABS:
            widgets.Button(tabs, title, lambda t=title: self._switch(t), kind="subtle",
                           height=30, font_size=9, padx=12).pack(side="left", padx=(0, 6))

        self.status = tk.Label(self, text="", bg=theme.BG, fg=theme.DIM,
                               font=theme.font(8), anchor="w", justify="left")
        self.status.pack(fill="x", padx=22, pady=(2, 4))

        self.list = widgets.ScrollFrame(self, bg=theme.BG)
        self.list.pack(fill="both", expand=True, padx=16, pady=(0, 12))

    # --- данные --------------------------------------------------------
    def _switch(self, title: str) -> None:
        self.tab.set(title)
        self._search()

    def _search(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.status.configure(text="Поиск…", fg=theme.DIM)
        query = self.query.get().strip()
        net = self.app.service.net
        instance = self.instance
        tab = self.tab.get()

        def work():
            try:
                data = modrinth.search(net, query, None, None, limit=30)
                self.app.post(self._render, data, None, tab)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._render, None, exc, tab)

        threading.Thread(target=work, daemon=True).start()

    def _render(self, data, error, tab) -> None:
        self.busy = False
        if not self.winfo_exists():
            return
        if error is not None:
            self.status.configure(text=f"Ошибка: {error}", fg=theme.RED)
            return
        hits = (data or {}).get("hits") or []
        categories = dict(TABS).get(tab)
        if categories:
            hits = [hit for hit in hits
                    if {c.lower() for c in (hit.get("categories") or [])} & set(categories)]
        compatible = [hit for hit in hits
                      if _hit_compatible(hit, self.instance.mc_version, self.instance.loader)]
        incompatible = [hit for hit in hits if hit not in compatible]
        self.hits = compatible + incompatible
        installed = 0
        for child in self.list.body.winfo_children():
            child.destroy()
        if not self.hits:
            tk.Label(self.list.body, text="Ничего не найдено", bg=theme.BG, fg=theme.DIM,
                     font=theme.font(10)).pack(anchor="w", padx=10, pady=16)
            self.status.configure(text="Попробуй другой запрос или категорию", fg=theme.DIM)
            return
        for hit in self.hits:
            if _hit_compatible(hit, self.instance.mc_version, self.instance.loader):
                installed += 1
            self._row(hit)
        self.status.configure(
            text=f"Найдено: {len(self.hits)} · совместимо с {short_version(self.instance.mc_version)}: "
                 f"{installed} · зависимости ставятся автоматически",
            fg=theme.DIM)

    def _row(self, hit: dict) -> None:
        ok = _hit_compatible(hit, self.instance.mc_version, self.instance.loader)
        card = widgets.Card(self.list.body, pad=10)
        card.pack(fill="x", pady=3)
        row = tk.Frame(card.body, bg=theme.SURFACE)
        row.pack(fill="x")

        slug = hit.get("slug") or hit.get("project_id")
        button = widgets.Button(row, "Установить", lambda s=slug, b=None: None,
                                kind="primary", height=32, font_size=9)
        button.pack(side="right", padx=(10, 0))
        button._command = lambda s=slug, b=button: self._install(s, b)
        if not ok:
            button.set_text("Несовместимо")
            button.set_kind("subtle")
            button.set_enabled(False)

        info = tk.Frame(row, bg=theme.SURFACE)
        info.pack(side="left", fill="x", expand=True)
        title_row = tk.Frame(info, bg=theme.SURFACE)
        title_row.pack(anchor="w")
        tk.Label(title_row, text=hit.get("title") or slug, bg=theme.SURFACE,
                 fg=theme.TEXT if ok else theme.DIM, font=theme.font(10, "bold"),
                 anchor="w").pack(side="left")
        downloads = int(hit.get("downloads") or 0)
        widgets.Badge(title_row, f"{downloads // 1000} тыс. загрузок", fg=theme.MUTED,
                      bg=theme.mix(theme.SURFACE, theme.MUTED, 0.14), size=8).pack(
            side="left", padx=(8, 0))
        if not ok:
            widgets.Badge(title_row, "несовместим", fg=theme.RED,
                          bg=theme.mix(theme.SURFACE, theme.RED, 0.14), size=8).pack(
                side="left", padx=(8, 0))
        description = (hit.get("description") or "").strip().replace("\n", " ")
        tk.Label(info, text=description[:170], bg=theme.SURFACE,
                 fg=theme.MUTED if ok else theme.DIM, font=theme.font(8), anchor="w",
                 justify="left", wraplength=520).pack(anchor="w", pady=(2, 0))

    # --- установка ------------------------------------------------------
    def _install(self, slug: str, button) -> None:
        if self.busy:
            return
        self.busy = True
        button.set_text("Ставлю…")
        button.set_enabled(False)
        self.status.configure(text=f"Устанавливаю {slug}…", fg=theme.YELLOW)
        net = self.app.service.net
        instance = self.instance

        def work():
            try:
                plan = modrinth.install_with_dependencies(
                    net, slug, instance.mods_dir, instance.mc_version, instance.loader)
                self.app.post(self._done, plan, None, slug, button)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._done, None, exc, slug, button)

        threading.Thread(target=work, daemon=True).start()

    def _done(self, plan, error, slug: str, button) -> None:
        self.busy = False
        if not self.winfo_exists():
            return
        if error is not None:
            self.status.configure(text=f"Ошибка: {error}", fg=theme.RED)
            button.set_text("Установить")
            button.set_enabled(True)
            return
        names = [item["name"] for item in (plan or [])]
        button.set_text("Установлено")
        button.set_kind("success")
        self.status.configure(text="Установлено: " + ", ".join(names), fg=theme.GREEN)
        self.app.log("Modrinth: " + ", ".join(names), "ok")
        if self.on_installed:
            self.on_installed()
