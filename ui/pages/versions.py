"""Страница «Версии»: виртуальный список версий и установка загрузчиков."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import font as tkfont

from iskra import loaders

from iskra.naming import version_label

from .. import theme, widgets

KIND_TITLES = {"release": "релиз", "snapshot": "snapshot", "old_beta": "бета", "old_alpha": "альфа"}
ROW_HEIGHT = 34


class VersionsPage(tk.Frame):
    page_title = "Версии"
    page_subtitle = ""

    def __init__(self, master, app) -> None:
        super().__init__(master, bg=theme.BG)
        self.app = app
        self._all: list[dict] = []
        self._items: list[dict] = []
        self._selected: str | None = None
        self._selected_index = -1
        self._installed: set[str] = set()
        self._loader_cache: dict[tuple[str, str], list[str]] = {}
        self._loading = False
        self._render_job = None
        self._build()

    # --- построение -------------------------------------------------------
    def _build(self) -> None:
        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True)

        left = tk.Frame(body, bg=theme.BG, width=470)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        card = widgets.Card(left, pad=12)
        card.pack(fill="both", expand=True)

        filters = tk.Frame(card.body, bg=theme.SURFACE)
        filters.pack(fill="x")
        self.search_var = tk.StringVar()
        self.search = widgets.Entry(filters, textvariable=self.search_var, width=22)
        self.search.pack(side="left", fill="x", expand=True)
        self.search_var.trace_add("write", lambda *_a: self._schedule_render())
        self.filter_var = tk.StringVar(value="Все")
        self.filter_box = widgets.Select(filters, textvariable=self.filter_var,
                                         values=["Все", "Релизы", "Snapshots", "Установленные"],
                                         width=16, height=34)
        self.filter_box.pack(side="left", padx=(8, 0))
        self.filter_box.bind("<<ComboboxSelected>>", lambda _e=None: self._render(reset_scroll=True))

        self.status_label = tk.Label(card.body, text="Загрузка списка версий…", bg=theme.SURFACE,
                                     fg=theme.DIM, font=theme.font(9), anchor="w")
        self.status_label.pack(fill="x", pady=(10, 6))

        self._name_font = tkfont.Font(font=theme.font(10, "bold"))
        self._meta_font = tkfont.Font(font=theme.font(8))
        self._state_font = tkfont.Font(font=theme.font(8, "bold"))
        self._glyph_font = tkfont.Font(font=theme.font(10))

        self.list = widgets.VirtualList(card.body, row_height=ROW_HEIGHT, bg=theme.SURFACE,
                                        on_select=self._on_row, on_install=self._on_install,
                                        install_zone=46)
        self.list.pack(fill="both", expand=True)

        right = tk.Frame(body, bg=theme.BG)
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self.detail_card = widgets.Card(right, pad=20)
        self.detail_card.pack(fill="both", expand=True)
        self._build_details()

    def _build_details(self) -> None:
        body = self.detail_card.body
        self.detail_title = tk.Label(body, text="Выбери версию", bg=theme.SURFACE, fg=theme.TEXT,
                                     font=theme.font(20, "bold"), anchor="w")
        self.detail_title.pack(anchor="w")
        self.detail_meta = None

        self.badge_row = tk.Frame(body, bg=theme.SURFACE)
        self.badge_row.pack(anchor="w", pady=(12, 0))
        self.type_badge = widgets.Badge(self.badge_row, "", fg=theme.BLUE,
                                        bg=theme.mix(theme.SURFACE, theme.BLUE, 0.16))
        self.state_badge = widgets.Badge(self.badge_row, "", fg=theme.GREEN,
                                         bg=theme.mix(theme.SURFACE, theme.GREEN, 0.16))

        action_row = tk.Frame(body, bg=theme.SURFACE)
        action_row.pack(anchor="w", pady=(18, 0))
        self.install_button = widgets.Button(action_row, "Установить", self._install_vanilla,
                                             kind="primary", height=38, font_size=10)
        self.install_button.pack(side="left", padx=(0, 8))
        self.install_button.set_enabled(False)
        self.play_button = widgets.Button(action_row, "Играть", self._play_version,
                                          kind="success", height=36, font_size=10, padx=16)
        self.play_button.pack(side="left", padx=(0, 8))
        self.play_button.set_enabled(False)
        self.instance_button = widgets.Button(action_row, "Создать сборку", self._create_instance,
                                              kind="ghost", height=38, font_size=10)
        self.instance_button.pack(side="left", padx=(8, 0))
        self.instance_button.set_enabled(False)

        widgets.Divider(body).pack(fill="x", pady=22)

        tk.Label(body, text="Загрузчик модов", bg=theme.SURFACE, fg=theme.TEXT,
                 font=theme.font(12, "bold"), anchor="w").pack(anchor="w")
        tk.Label(body, text="Сначала ставится ванильная версия, затем загрузчик.",
                 bg=theme.SURFACE, fg=theme.DIM, font=theme.font(9),
                 anchor="w").pack(anchor="w", pady=(2, 10))

        grid = tk.Frame(body, bg=theme.SURFACE)
        grid.pack(anchor="w", fill="x")
        tk.Label(grid, text="Тип", bg=theme.SURFACE, fg=theme.DIM, font=theme.font(9),
                 width=10, anchor="w").grid(row=0, column=0, sticky="w", pady=4)
        self.loader_var = tk.StringVar(value="Vanilla")
        self.loader_box = widgets.Select(grid, textvariable=self.loader_var,
                                         values=["Vanilla", "Fabric", "Quilt", "Forge", "NeoForge"],
                                         width=20, height=34)
        self.loader_box.grid(row=0, column=1, sticky="w", pady=4)
        self.loader_box.bind("<<ComboboxSelected>>", lambda _e=None: self._on_loader_change())

        tk.Label(grid, text="Версия", bg=theme.SURFACE, fg=theme.DIM, font=theme.font(9),
                 width=10, anchor="w").grid(row=1, column=0, sticky="w", pady=4)
        self.loader_version_var = tk.StringVar(value="последняя")
        self.loader_version_box = widgets.Select(grid, textvariable=self.loader_version_var,
                                                 values=["последняя"], width=20, height=34)
        self.loader_version_box.grid(row=1, column=1, sticky="w", pady=4)

        self.loader_button = widgets.Button(body, "Установить с загрузчиком", self._install_loader,
                                            kind="ghost", height=36, font_size=10)
        self.loader_button.pack(anchor="w", pady=(14, 0))
        self.loader_button.set_enabled(False)

        self.hint = tk.Label(body, text="", bg=theme.SURFACE, fg=theme.DIM, font=theme.font(9),
                             anchor="w", justify="left", wraplength=520)
        self.hint.pack(anchor="w", pady=(14, 0))

    # --- данные ------------------------------------------------------------
    def on_show(self) -> None:
        self._installed = set(self.app.service.installed_versions())
        if not self._all and not self._loading:
            self._load_versions()
        else:
            self._render()

    def refresh(self) -> None:
        self._installed = set(self.app.service.installed_versions())
        self._render()
        if self._selected:
            self._select(self._selected)

    def _load_versions(self) -> None:
        self._loading = True

        def work():
            try:
                versions = self.app.service.meta.versions()
                self.app.post(self._on_versions, versions, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._on_versions, None, exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_versions(self, versions, error) -> None:
        self._loading = False
        if error is not None:
            self.status_label.configure(text=f"Не удалось получить список: {error}", fg=theme.RED)
            return
        self._all = versions or []
        self.status_label.configure(text=f"Версий: {len(self._all)}", fg=theme.DIM)
        self._render(reset_scroll=True)

    def _schedule_render(self) -> None:
        if self._render_job is not None:
            self.after_cancel(self._render_job)
        self._render_job = self.after(180, lambda: self._render(reset_scroll=True))

    def _filtered(self) -> list[dict]:
        query = self.search_var.get().strip().lower()
        mode = self.filter_var.get()
        result = []
        for item in self._all:
            vid = str(item.get("id", ""))
            if query and query not in vid.lower():
                continue
            kind = item.get("type")
            if mode == "Релизы" and kind != "release":
                continue
            if mode == "Snapshots" and kind != "snapshot":
                continue
            if mode == "Установленные" and vid not in self._installed:
                continue
            result.append(item)
        return result

    # --- отрисовка списка ----------------------------------------------------
    def _render(self, reset_scroll: bool = False) -> None:
        self._render_job = None
        self._items = self._filtered()
        if self._items:
            self.status_label.configure(text=f"Версий: {len(self._items)}", fg=theme.DIM)
        else:
            self.status_label.configure(text="Ничего не найдено", fg=theme.DIM)
        self._selected_index = next(
            (index for index, item in enumerate(self._items) if item.get("id") == self._selected), -1)
        self.list.set_rows(len(self._items), self._paint_row)
        self.list.set_selected(self._selected_index)
        if reset_scroll:
            self.list.to_top()

    def _meta_text(self, item: dict) -> str:
        vid = str(item.get("id") or "")
        kind = KIND_TITLES.get(str(item.get("type")), str(item.get("type") or ""))
        date = str(item.get("releaseTime") or "")[:10]
        if "snapshot" in vid or "снапшот" in vid:
            kind = ""
        if kind and date:
            return f"{kind} · {date}"
        return kind or date

    def _paint_row(self, canvas: tk.Canvas, index: int, y: float, width: int, height: int,
                   selected: bool, hovered: bool) -> None:
        item = self._items[index]
        vid = str(item.get("id", ""))
        installed = vid in self._installed
        background = theme.SURFACE_HI if (selected or hovered) else theme.SURFACE
        canvas.create_rectangle(0, y, width, y + height, fill=background, outline="")
        canvas.create_line(12, y + height - 0.5, width - 12, y + height - 0.5, fill="#1b1f2b")

        name_x = 14
        label = version_label(vid)
        color = theme.ACCENT if selected else theme.TEXT
        query = self.search_var.get().strip().lower() if getattr(self, "search_var", None) else ""
        index = label.lower().find(query) if query else -1
        if index < 0:
            canvas.create_text(name_x, y + height / 2, anchor="w", text=label,
                               fill=color, font=self._name_font)
        else:
            before = label[:index]
            match = label[index:index + len(query)]
            after = label[index + len(query):]
            cursor = name_x
            if before:
                canvas.create_text(cursor, y + height / 2, anchor="w", text=before,
                                   fill=color, font=self._name_font)
                cursor += self._name_font.measure(before)
            match_width = self._name_font.measure(match)
            canvas.create_rectangle(cursor - 2, y + height / 2 - 9,
                                    cursor + match_width + 2, y + height / 2 + 9,
                                    fill=theme.ACCENT, outline="")
            canvas.create_text(cursor, y + height / 2, anchor="w", text=match,
                               fill=theme.ACCENT_TEXT, font=self._name_font)
            cursor += match_width
            if after:
                canvas.create_text(cursor, y + height / 2, anchor="w", text=after,
                                   fill=color, font=self._name_font)
        meta_x = name_x + self._name_font.measure(label) + 16
        if meta_x < width - 170:
            canvas.create_text(meta_x, y + height / 2 + 1, anchor="w", text=self._meta_text(item),
                               fill=theme.DIM, font=self._meta_font)

        if installed:
            canvas.create_text(width - 16, y + height / 2, anchor="e", text="установлена",
                               fill=theme.GREEN, font=self._state_font)
        else:
            from iskra import icon as icon_module

            pill_fill = theme.SURFACE_PRESS if hovered else theme.SURFACE_HI
            image = widgets.rounded_photo(30, 24, 8, pill_fill, background)
            top = y + (height - 24) / 2
            canvas.create_image(width - 44, top, anchor="nw", image=image)
            glyph = icon_module.glyph_photo("download", theme.ACCENT, 16)
            if glyph is not None:
                canvas.create_image(width - 29, top + 12, image=glyph)
                self._glyphs = getattr(self, "_glyphs", {})
                self._glyphs[id(glyph)] = glyph

    # --- выбор --------------------------------------------------------------
    def _on_row(self, index: int) -> None:
        if 0 <= index < len(self._items):
            self._select(str(self._items[index].get("id", "")))

    def _on_install(self, index: int) -> None:
        if not (0 <= index < len(self._items)):
            return
        vid = str(self._items[index].get("id", ""))
        self._select(vid)
        if vid in self._installed:
            return
        self._install_vanilla()

    def _select(self, vid: str, scroll: bool = False) -> None:
        self._selected = vid
        self._selected_index = next(
            (index for index, item in enumerate(self._items) if item.get("id") == vid), -1)
        self.list.set_selected(self._selected_index)
        if scroll and self._selected_index >= 0:
            self.list.ensure_visible(self._selected_index)

        item = next((entry for entry in self._all if entry.get("id") == vid), {})
        kind = KIND_TITLES.get(str(item.get("type")), "?")
        date = str(item.get("releaseTime") or "")[:10]
        self.detail_title.configure(text=version_label(vid))
        self.type_badge.set_text(kind.upper())
        if not self.type_badge.winfo_manager():
            self.type_badge.pack(side="left")
            self.state_badge.pack(side="left", padx=(6, 0))
        installed = vid in self._installed
        self.state_badge.set_text("установлена" if installed else "не установлена")
        self.state_badge.set_color(theme.GREEN if installed else theme.MUTED,
                                   theme.mix(theme.SURFACE, theme.GREEN if installed else theme.MUTED, 0.16))
        self.install_button.set_text("Переустановить" if installed else "Установить")
        self.install_button.set_enabled(True)
        self.play_button.set_enabled(bool(installed))
        self.instance_button.set_enabled(True)
        self.loader_button.set_enabled(True)
        self._refresh_loader_versions()
        self.hint.configure(text=f"Папка версии: {self.app.service.paths.version_dir(vid)}")

    # --- загрузчики ----------------------------------------------------------
    def _loader_key(self) -> str:
        name = self.loader_var.get().lower()
        return {"vanilla": "vanilla", "fabric": "fabric", "quilt": "quilt",
                "forge": "forge", "neoforge": "neoforge"}.get(name, "vanilla")

    def _on_loader_change(self) -> None:
        self._refresh_loader_versions()

    def _refresh_loader_versions(self) -> None:
        kind = self._loader_key()
        game = self._selected or ""
        if kind == "vanilla" or not game:
            self.loader_version_box.configure(values=["последняя"])
            self.loader_version_var.set("последняя")
            return
        key = (kind, game)
        cached = self._loader_cache.get(key)
        if cached:
            self.loader_version_box.configure(values=["последняя"] + cached)
            self.loader_version_var.set("последняя")
            return
        self.loader_version_box.configure(values=["загрузка…"])
        self.loader_version_var.set("загрузка…")

        def work():
            try:
                if kind == "fabric":
                    values = [item["version"] for item in loaders.fabric_loaders(self.app.service.net, game)]
                elif kind == "quilt":
                    values = [item["version"] for item in loaders.quilt_loaders(self.app.service.net, game)]
                elif kind == "forge":
                    values = loaders.forge_versions(self.app.service.net, game)
                else:
                    values = loaders.neoforge_versions(self.app.service.net, game)
                self.app.post(self._on_loader_list, key, values, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._on_loader_list, key, [], exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_loader_list(self, key, values, error) -> None:
        self._loader_cache[key] = values
        if (self._loader_key(), self._selected or "") != key:
            return
        if error is not None or not values:
            self.loader_version_box.configure(values=["последняя"])
            self.loader_version_var.set("последняя")
            self.hint.configure(text="Для этой версии загрузчик не найден")
            return
        self.loader_version_box.configure(values=["последняя"] + values)
        self.loader_version_var.set("последняя")

    # --- действия -------------------------------------------------------------
    def _install_vanilla(self) -> None:
        vid = self._selected
        if not vid:
            return
        service = self.app.service

        force = vid in self._installed

        def work(progress, token):
            return service.install_version(vid, progress, token, force=force)

        self.app.run_job(f"Установка {vid}", work,
                         on_done=lambda _result: self._after_install(vid))

    def _play_version(self) -> None:
        """Запускает версию напрямую: сборка создаётся сама, если её нет."""
        vid = self._selected
        if not vid:
            return
        try:
            instance = self.app.service.instance_for_version(vid)
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"Не удалось подготовить сборку для {vid}: {exc}", "error")
            return
        self.app.select_instance(instance.id)
        self.app.show_page("home")
        self.app.launch_instance(instance)

    def _quick_install(self, vid: str) -> None:
        self._select(vid)
        self._install_vanilla()

    def _install_loader(self) -> None:
        vid = self._selected
        if not vid:
            return
        kind = self._loader_key()
        version = self.loader_version_var.get()
        if version in ("последняя", "загрузка…"):
            version = ""
        service = self.app.service

        def work(progress, token):
            return service.install_loader(kind, vid, version, progress, token)

        label = "Vanilla" if kind == "vanilla" else kind.capitalize()
        self.app.run_job(f"Установка {label} для {vid}", work,
                         on_done=lambda _result: self._after_install(vid))

    def _after_install(self, vid: str) -> None:
        self._installed = set(self.app.service.installed_versions())
        self._render()
        self._select(vid, scroll=True)
        self.app.log(f"Версия {vid} установлена", "ok")
        self.app.refresh_ui()

    def _create_instance(self) -> None:
        vid = self._selected
        if not vid:
            return
        from .instances import NewInstanceDialog
        NewInstanceDialog(self.app, preset_version=vid, preset_loader=self._loader_key())
