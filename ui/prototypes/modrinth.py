"""Два прототипа вкладки «Моды / Modrinth» (заглушки с фейковыми данными).

А — встроенный браузер: панель с адресной строкой и «страницей» Modrinth.
Б — нативный интерфейс на Tkinter: карточки, вкладки категорий, установка.
"""

from __future__ import annotations

import tkinter as tk

from .. import theme, widgets

LOADER = "Fabric"
GAME = "1.21.11"

MODS = {
    "base": [
        {"title": "Sodium", "desc": "Современный движок рендера, главный мод на FPS",
         "downloads": 41_234_567, "deps": ["Fabric API"], "optional": [],
         "compatible": True},
        {"title": "Lithium", "desc": "Оптимизация игровой логики без потери механик",
         "downloads": 21_000_000, "deps": [], "optional": [], "compatible": True},
        {"title": "Fabric API", "desc": "Базовые API для большинства Fabric-модов",
         "downloads": 88_000_000, "deps": [], "optional": [], "compatible": True},
        {"title": "OptiFine", "desc": "Оптимизация и шейдеры — только для Forge",
         "downloads": 120_000_000, "deps": [], "optional": [], "compatible": False},
    ],
    "optimization": [
        {"title": "Krypton", "desc": "Сетевая оптимизация: меньше лагов на серверах",
         "downloads": 4_100_000, "deps": [], "optional": ["Fabric API"], "compatible": True},
        {"title": "FerriteCore", "desc": "Экономия памяти на моделях и текстурах",
         "downloads": 9_800_000, "deps": [], "optional": [], "compatible": True},
        {"title": "Starlight", "desc": "Ускорение освещения мира",
         "downloads": 6_400_000, "deps": [], "optional": [], "compatible": True},
    ],
    "graphics": [
        {"title": "Iris Shaders", "desc": "Шейдеры, совместимые с OptiFine-паками",
         "downloads": 9_000_000, "deps": ["Sodium"], "optional": ["Sodium Extra"],
         "compatible": True},
        {"title": "Zoomify", "desc": "Зум и плавное приближение",
         "downloads": 2_200_000, "deps": [], "optional": [], "compatible": True},
        {"title": "Continuity", "desc": "Соединённые текстуры без OptiFine",
         "downloads": 1_700_000, "deps": [], "optional": [], "compatible": True},
    ],
}

TABS = (("base", "База"), ("optimization", "Оптимизация"), ("graphics", "Графика и QoL"))


def _modal(parent, title: str, width: int, height: int) -> tk.Toplevel:
    window = tk.Toplevel(parent)
    window.title(title)
    window.configure(bg=theme.BG)
    window.geometry(f"{width}x{height}")
    window.transient(parent)
    window.update_idletasks()
    try:
        window.grab_set()
    except tk.TclError:
        pass
    return window


def _card_row(parent, mod: dict, on_install) -> None:
    card = widgets.Card(parent, pad=12)
    card.pack(fill="x", pady=4)
    row = tk.Frame(card.body, bg=theme.SURFACE)
    row.pack(fill="x")

    buttons = tk.Frame(row, bg=theme.SURFACE)
    buttons.pack(side="right", padx=(10, 0))
    install = widgets.Button(buttons, "Установить", lambda m=mod: on_install(m, install),
                             kind="primary", height=32, font_size=9)
    install.pack()
    if not mod["compatible"]:
        install.set_text("Недоступно")
        install.set_kind("subtle")
        install.set_enabled(False)

    info = tk.Frame(row, bg=theme.SURFACE)
    info.pack(side="left", fill="x", expand=True)
    title = tk.Frame(info, bg=theme.SURFACE)
    title.pack(anchor="w")
    tk.Label(title, text=mod["title"], bg=theme.SURFACE,
             fg=theme.TEXT if mod["compatible"] else theme.DIM,
             font=theme.font(11, "bold"), anchor="w").pack(side="left")
    widgets.Badge(title, f"{mod['downloads'] // 1000} тыс. загрузок", fg=theme.MUTED,
                  bg=theme.mix(theme.SURFACE, theme.MUTED, 0.14), size=8).pack(
        side="left", padx=(8, 0))
    if not mod["compatible"]:
        widgets.Badge(title, "несовместим", fg=theme.RED,
                      bg=theme.mix(theme.SURFACE, theme.RED, 0.14), size=8).pack(
            side="left", padx=(8, 0))
    tk.Label(info, text=mod["desc"], bg=theme.SURFACE,
             fg=theme.MUTED if mod["compatible"] else theme.DIM,
             font=theme.font(9), anchor="w", justify="left",
             wraplength=430).pack(anchor="w", pady=(2, 0))

    deps = []
    if mod["deps"]:
        deps.append("зависимости: " + ", ".join(mod["deps"]))
    if mod["optional"]:
        deps.append("опционально: " + ", ".join(mod["optional"]))
    if deps:
        tk.Label(info, text="  ·  ".join(deps), bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(8), anchor="w", justify="left").pack(anchor="w", pady=(3, 0))


class NativeModsPrototype:
    """Вариант Б: полностью нативный интерфейс на Tkinter."""

    def __init__(self, parent) -> None:
        self.window = _modal(parent, "Прототип Б — нативный Modrinth", 900, 620)
        self.tab = tk.StringVar(value="base")
        self.installed: list[str] = []
        self._build()

    def _build(self) -> None:
        header = tk.Frame(self.window, bg=theme.BG)
        header.pack(fill="x", padx=20, pady=(16, 6))
        tk.Label(header, text="Modrinth", bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(18, "bold")).pack(side="left")
        tk.Label(header, text=f"   {GAME} · {LOADER}", bg=theme.BG, fg=theme.DIM,
                 font=theme.font(9)).pack(side="left")

        search = tk.Frame(self.window, bg=theme.BG)
        search.pack(fill="x", padx=20, pady=(4, 2))
        self.query = widgets.Entry(search, width=40)
        self.query.pack(side="left", fill="x", expand=True)
        widgets.Button(search, "Найти", lambda: None, kind="primary",
                       height=34, font_size=9).pack(side="left", padx=(6, 0))

        tabs = tk.Frame(self.window, bg=theme.BG)
        tabs.pack(fill="x", padx=20, pady=(10, 4))
        for key, title in TABS:
            widgets.Button(tabs, title, lambda k=key: self._switch(k), kind="subtle",
                           height=30, font_size=9, padx=12).pack(side="left", padx=(0, 6))

        self.status = tk.Label(self.window, text="Выбери мод и нажми «Установить» — "
                                                 "зависимости подтянутся сами",
                               bg=theme.BG, fg=theme.DIM, font=theme.font(8), anchor="w")
        self.status.pack(fill="x", padx=22, pady=(2, 4))

        self.list = widgets.ScrollFrame(self.window, bg=theme.BG)
        self.list.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        self._render()

    def _switch(self, key: str) -> None:
        self.tab.set(key)
        self._render()

    def _render(self) -> None:
        for child in self.list.body.winfo_children():
            child.destroy()
        for mod in MODS[self.tab.get()]:
            _card_row(self.list.body, mod, self._install)

    def _install(self, mod: dict, button) -> None:
        if mod["title"] in self.installed:
            return
        button.set_text("Установка…")
        button.set_enabled(False)
        chain = [mod["title"]] + list(mod["deps"])
        self.status.configure(text="Ставлю: " + ", ".join(chain))

        def finish() -> None:
            self.installed.append(mod["title"])
            button.set_text("Установлено")
            button.set_kind("success")
            note = f"{mod['title']} установлен"
            if mod["deps"]:
                note += " · зависимости: " + ", ".join(mod["deps"])
            if mod["optional"]:
                note += " · опциональные не ставлю: " + ", ".join(mod["optional"])
            self.status.configure(text=note)

        self.window.after(700, finish)


class BrowserModsPrototype:
    """Вариант А: панель встроенного браузера (движок — заглушка)."""

    def __init__(self, parent) -> None:
        self.window = _modal(parent, "Прототип А — встроенный браузер", 920, 640)
        self.tab = tk.StringVar(value="base")
        self.installed: list[str] = []
        self._build()

    def _build(self) -> None:
        bar = tk.Frame(self.window, bg=theme.SIDEBAR)
        bar.pack(fill="x")
        for symbol in ("←", "→", "⟳"):
            tk.Label(bar, text=symbol, bg=theme.SIDEBAR, fg=theme.MUTED,
                     font=theme.font(11), padx=8).pack(side="left")
        url = tk.Label(bar, text="modrinth.com/mods?q=&g=1.21.11&l=fabric", bg=theme.SURFACE_HI,
                       fg=theme.TEXT, font=theme.font(9), anchor="w", padx=10, pady=6)
        url.pack(side="left", fill="x", expand=True, padx=6, pady=6)
        widgets.Badge(bar, "движок-заглушка", fg=theme.YELLOW,
                      bg=theme.mix(theme.SIDEBAR, theme.YELLOW, 0.2), size=8).pack(
            side="right", padx=8)

        page = tk.Frame(self.window, bg=theme.BG)
        page.pack(fill="both", expand=True)
        head = tk.Frame(page, bg=theme.BG)
        head.pack(fill="x", padx=18, pady=(14, 4))
        tk.Label(head, text="Modrinth", bg=theme.BG, fg=theme.ACCENT,
                 font=theme.font(17, "bold")).pack(side="left")
        tk.Label(head, text=f"   {GAME} · {LOADER}", bg=theme.BG, fg=theme.DIM,
                 font=theme.font(9)).pack(side="left")

        tabs = tk.Frame(page, bg=theme.BG)
        tabs.pack(fill="x", padx=18, pady=(6, 4))
        for key, title in TABS:
            widgets.Button(tabs, title, lambda k=key: self._switch(k), kind="subtle",
                           height=28, font_size=8, padx=10).pack(side="left", padx=(0, 6))

        self.status = tk.Label(page, text="Страница Modrinth открыта внутри лаунчера "
                                          "(демонстрация вёрстки)",
                               bg=theme.BG, fg=theme.DIM, font=theme.font(8), anchor="w")
        self.status.pack(fill="x", padx=20, pady=(2, 4))

        self.list = widgets.ScrollFrame(page, bg=theme.BG)
        self.list.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self._render()

    def _switch(self, key: str) -> None:
        self.tab.set(key)
        self._render()

    def _render(self) -> None:
        for child in self.list.body.winfo_children():
            child.destroy()
        for mod in MODS[self.tab.get()]:
            _card_row(self.list.body, mod, self._install)

    def _install(self, mod: dict, button) -> None:
        if mod["title"] in self.installed:
            return
        button.set_text("Установка…")
        button.set_enabled(False)

        def finish() -> None:
            self.installed.append(mod["title"])
            button.set_text("Установлено")
            button.set_kind("success")
            self.status.configure(
                text=f"«{mod['title']}» установлен из встроенного браузера"
                     + (" + зависимости" if mod["deps"] else ""))

        self.window.after(700, finish)
