"""Диалоги: управление модами сборки и поиск модов на Modrinth."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from iskra import modrinth
from iskra.util import human_size, open_in_explorer

from .. import theme, widgets

LOADER_TITLES = {"vanilla": "Vanilla", "fabric": "Fabric", "quilt": "Quilt",
                 "forge": "Forge", "neoforge": "NeoForge"}


def open_mods_dialog(app, instance) -> None:
    ModsDialog(app, instance)


class ModsDialog(tk.Toplevel):
    def __init__(self, app, instance) -> None:
        super().__init__(app)
        self.app = app
        self.instance = instance
        self.title(f"Моды — {instance.name}")
        self.configure(bg=theme.BG)
        self.geometry("800x580")
        self.transient(app)
        self._build()
        self.refresh()
        self.bind("<Escape>", lambda _e=None: self.destroy())

    def _build(self) -> None:
        header = tk.Frame(self, bg=theme.BG)
        header.pack(fill="x", padx=20, pady=(16, 6))
        tk.Label(header, text=self.instance.name, bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(16, "bold"), anchor="w").pack(anchor="w")
        self.subtitle = tk.Label(header, text="", bg=theme.BG, fg=theme.DIM,
                                 font=theme.font(9), anchor="w")
        self.subtitle.pack(anchor="w")

        toolbar = tk.Frame(self, bg=theme.BG)
        toolbar.pack(fill="x", padx=20, pady=(6, 8))
        widgets.Button(toolbar, "Добавить .jar", self._add_files, kind="ghost",
                       height=32, font_size=9).pack(side="left")
        widgets.Button(toolbar, "Скачать с Modrinth", self._open_modrinth, kind="primary",
                       height=32, font_size=9).pack(side="left", padx=6)
        widgets.Button(toolbar, "Открыть папку",
                       lambda: open_in_explorer(self.instance.mods_dir), kind="subtle",
                       height=32, font_size=9).pack(side="left")
        self.counter = tk.Label(toolbar, text="", bg=theme.BG, fg=theme.DIM, font=theme.font(9))
        self.counter.pack(side="right")

        self.list = widgets.ScrollFrame(self, bg=theme.BG)
        self.list.pack(fill="both", expand=True, padx=16, pady=(0, 14))

    # --- список ---------------------------------------------------------------
    def refresh(self) -> None:
        for child in self.list.body.winfo_children():
            child.destroy()
        mods = self.instance.list_mods()
        enabled = sum(1 for mod in mods if mod["enabled"])
        self.counter.configure(text=f"включено {enabled} из {len(mods)}")
        from iskra.naming import short_version

        loader = LOADER_TITLES.get(self.instance.loader, self.instance.loader)
        path_text = str(self.instance.mods_dir)
        if len(path_text) > 62:
            path_text = "…" + path_text[-59:]
        self.subtitle.configure(
            text=f"{short_version(self.instance.mc_version)} · {loader} · {path_text}")
        if not mods:
            tk.Label(self.list.body, text="Модов нет. Добавь .jar или скачай с Modrinth.",
                     bg=theme.BG, fg=theme.DIM, font=theme.font(10)).pack(anchor="w", padx=10, pady=16)
            return
        for mod in mods:
            self._row(mod)

    def _row(self, mod: dict) -> None:
        row = tk.Frame(self.list.body, bg=theme.SURFACE)
        row.pack(fill="x", pady=2)
        inner = tk.Frame(row, bg=theme.SURFACE)
        inner.pack(fill="x", padx=12, pady=8)

        toggle = widgets.Button(
            inner, "Выключить" if mod["enabled"] else "Включить",
            lambda m=mod: self._toggle(m),
            kind="success" if mod["enabled"] else "subtle",
            width=96, height=28, font_size=8, padx=6)
        toggle.pack(side="left")

        text = tk.Frame(inner, bg=theme.SURFACE)
        text.pack(side="left", padx=12, fill="x", expand=True)
        title = mod["name"] if mod["enabled"] else f"{mod['name']}  · выключен"
        tk.Label(text, text=title, bg=theme.SURFACE,
                 fg=theme.TEXT if mod["enabled"] else theme.DIM,
                 font=theme.font(9, "bold"), anchor="w", justify="left",
                 wraplength=430).pack(anchor="w")
        tk.Label(text, text=human_size(mod["size"]), bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(8), anchor="w").pack(anchor="w")

        widgets.Button(inner, "", lambda m=mod: self._delete(m), kind="danger",
                       width=30, height=26, font_size=11, padx=0,
                       glyph="x").pack(side="right")

    # --- действия ---------------------------------------------------------------
    def _toggle(self, mod: dict) -> None:
        try:
            self.instance.set_mod_enabled(mod["file"], not mod["enabled"])
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Моды", str(exc), parent=self)
        self.refresh()

    def _delete(self, mod: dict) -> None:
        if not messagebox.askyesno("Моды", f"Удалить {mod['name']}?", parent=self):
            return
        self.instance.delete_mod(mod["file"])
        self.refresh()

    def _add_files(self) -> None:
        paths = filedialog.askopenfilenames(parent=self, title="Файлы модов",
                                            filetypes=[("Minecraft mod", "*.jar")])
        for path in paths:
            try:
                self.instance.add_mod_file(path)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Моды", str(exc), parent=self)
        self.refresh()

    def _open_modrinth(self) -> None:
        from .modrinth_dialog import ModrinthDialog as NativeModrinth
        NativeModrinth(self, self.app, self.instance, on_installed=self.refresh)


class ModrinthDialog(tk.Toplevel):
    def __init__(self, parent, app, instance, on_installed=None) -> None:
        super().__init__(parent)
        self.app = app
        self.instance = instance
        self.on_installed = on_installed
        self.title("Modrinth — поиск модов")
        self.configure(bg=theme.BG)
        self.geometry("760x560")
        self.transient(parent)
        self._build()
        self.after(150, self._search)

    def _build(self) -> None:
        header = tk.Frame(self, bg=theme.BG)
        header.pack(fill="x", padx=18, pady=(14, 8))
        tk.Label(header, text="Modrinth", bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(15, "bold")).pack(side="left")
        tk.Label(header, text=f"  для {self.instance.mc_version} · "
                              f"{LOADER_TITLES.get(self.instance.loader, self.instance.loader)}",
                 bg=theme.BG, fg=theme.DIM, font=theme.font(9)).pack(side="left")

        search_row = tk.Frame(self, bg=theme.BG)
        search_row.pack(fill="x", padx=18)
        self.query_var = tk.StringVar()
        entry = widgets.Entry(search_row, textvariable=self.query_var, width=44)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind_return(self._search)
        widgets.Button(search_row, "Найти", self._search, kind="primary", height=34,
                       font_size=9).pack(side="left", padx=6)

        self.status = tk.Label(self, text="", bg=theme.BG, fg=theme.DIM, font=theme.font(9), anchor="w")
        self.status.pack(fill="x", padx=20, pady=(8, 4))

        self.list = widgets.ScrollFrame(self, bg=theme.BG)
        self.list.pack(fill="both", expand=True, padx=14, pady=(0, 12))

    def _search(self) -> None:
        query = self.query_var.get().strip()
        self.status.configure(text="Поиск…")
        for child in self.list.body.winfo_children():
            child.destroy()
        net = self.app.service.net
        instance = self.instance

        def work():
            try:
                data = modrinth.search(net, query, instance.mc_version,
                                       instance.loader if instance.loader != "vanilla" else None,
                                       limit=18)
                self.app.post(self._render, data, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._render, None, exc)

        threading.Thread(target=work, daemon=True).start()

    def _render(self, data, error) -> None:
        if not self.winfo_exists():
            return
        if error is not None:
            self.status.configure(text=f"Ошибка: {error}", fg=theme.RED)
            return
        hits = (data or {}).get("hits") or []
        self.status.configure(text=f"Найдено: {(data or {}).get('total_hits', len(hits))}", fg=theme.DIM)
        if not hits:
            tk.Label(self.list.body, text="Ничего не найдено", bg=theme.BG, fg=theme.DIM,
                     font=theme.font(10)).pack(anchor="w", padx=10, pady=16)
            return
        for hit in hits:
            row = tk.Frame(self.list.body, bg=theme.SURFACE)
            row.pack(fill="x", pady=2)
            inner = tk.Frame(row, bg=theme.SURFACE)
            inner.pack(fill="x", padx=12, pady=8)
            slug = hit.get("slug") or hit.get("project_id")
            # кнопку пакуем первой, иначе длинный текст выдавливает её за окно
            widgets.Button(inner, "Установить",
                           lambda s=slug: self._install(s), kind="ghost",
                           height=32, font_size=9).pack(side="right", padx=(10, 0))
            info = tk.Frame(inner, bg=theme.SURFACE)
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=hit.get("title") or hit.get("slug"), bg=theme.SURFACE,
                     fg=theme.TEXT, font=theme.font(10, "bold"), anchor="w",
                     justify="left", wraplength=470).pack(anchor="w")
            description = (hit.get("description") or "").strip().replace("\n", " ")
            tk.Label(info, text=description[:160], bg=theme.SURFACE, fg=theme.MUTED,
                     font=theme.font(8), anchor="w", justify="left",
                     wraplength=470).pack(anchor="w")
            tk.Label(info, text=f"загрузок: {int(hit.get('downloads') or 0):,}".replace(",", " "),
                     bg=theme.SURFACE, fg=theme.DIM, font=theme.font(8), anchor="w").pack(anchor="w")

    def _install(self, slug: str) -> None:
        self.status.configure(text=f"Скачиваю {slug}…", fg=theme.YELLOW)
        net = self.app.service.net
        instance = self.instance

        def work():
            try:
                path = modrinth.install_mod(net, slug, instance.mods_dir,
                                            instance.mc_version, instance.loader)
                self.app.post(self._installed, path, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._installed, None, exc)

        threading.Thread(target=work, daemon=True).start()

    def _installed(self, path, error) -> None:
        if not self.winfo_exists():
            return
        if error is not None:
            self.status.configure(text=f"Ошибка: {error}", fg=theme.RED)
            return
        self.status.configure(text=f"Установлено: {path.name}", fg=theme.GREEN)
        self.app.log(f"Мод установлен: {path.name}", "ok")
        if self.on_installed:
            self.on_installed()


def show_report(app, report, on_repair=None) -> None:
    """Окно с результатами проверки целостности."""
    from iskra.verify import KIND_TITLES

    window = tk.Toplevel(app)
    window.title("Проверка файлов")
    window.configure(bg=theme.BG)
    window.geometry("620x460")
    window.transient(app)

    head = tk.Frame(window, bg=theme.BG)
    head.pack(fill="x", padx=20, pady=(18, 6))
    tk.Label(head, text="Проверка файлов", bg=theme.BG, fg=theme.TEXT,
             font=theme.font(15, "bold"), anchor="w").pack(anchor="w")
    tk.Label(head, text=report.version_id, bg=theme.BG, fg=theme.DIM,
             font=theme.font(9), anchor="w").pack(anchor="w", pady=(2, 0))

    summary = tk.Label(window, text=report.summary(), bg=theme.BG,
                       fg=theme.GREEN if report.ok else theme.YELLOW,
                       font=theme.font(10, "bold"), anchor="w")
    summary.pack(anchor="w", padx=20, pady=(4, 10))

    if report.ok:
        tk.Label(window, text="Файлы игры в порядке — можно запускать.",
                 bg=theme.BG, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(
            anchor="w", padx=20)
    else:
        tk.Label(window, text="Что битое (починится скачиванием заново):",
                 bg=theme.BG, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(
            anchor="w", padx=20, pady=(0, 6))
        body = widgets.ScrollFrame(window, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        for issue in report.issues[:200]:
            row = tk.Frame(body.body, bg=theme.SURFACE)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=KIND_TITLES.get(issue.kind, issue.kind), bg=theme.SURFACE,
                     fg=theme.DIM, font=theme.font(8), width=14, anchor="w").pack(side="left", padx=8)
            tk.Label(row, text=issue.label, bg=theme.SURFACE, fg=theme.TEXT,
                     font=theme.font(9), anchor="w").pack(side="left", fill="x", expand=True)
            tk.Label(row, text=issue.reason, bg=theme.SURFACE, fg=theme.RED,
                     font=theme.font(8), anchor="e").pack(side="right", padx=8)

    buttons = tk.Frame(window, bg=theme.BG)
    buttons.pack(fill="x", padx=20, pady=(0, 16))
    widgets.Button(buttons, "Закрыть", window.destroy, kind="ghost",
                   height=34, font_size=9).pack(side="right")
    if not report.ok and on_repair is not None:
        widgets.Button(buttons, "Починить", lambda: (window.destroy(), on_repair()),
                       kind="primary", height=34, font_size=9).pack(side="right", padx=(0, 8))
