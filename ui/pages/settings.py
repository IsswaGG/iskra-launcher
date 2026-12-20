"""Страница настроек: аккаунт, Java, память, окно, аргументы."""

from __future__ import annotations

import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from iskra import APP_VERSION
from iskra.util import human_size, open_in_explorer

from .. import theme, widgets


def _card(parent, title: str, subtitle: str = "") -> tk.Frame:
    card = widgets.Card(parent, pad=18)
    card.pack(fill="x", pady=(0, 12))
    tk.Label(card.body, text=title, bg=theme.SURFACE, fg=theme.TEXT,
             font=theme.font(12, "bold"), anchor="w").pack(anchor="w")
    if subtitle:
        tk.Label(card.body, text=subtitle, bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(9), anchor="w").pack(anchor="w", pady=(2, 10))
    else:
        tk.Frame(card.body, bg=theme.SURFACE, height=8).pack()
    return card.body


class SettingsPage(tk.Frame):
    page_title = "Настройки"
    page_subtitle = ""

    def __init__(self, master, app) -> None:
        super().__init__(master, bg=theme.BG)
        self.app = app
        self.service = app.service
        self._build()

    # --- построение --------------------------------------------------------
    def _build(self) -> None:
        self.scroll = widgets.ScrollFrame(self, bg=theme.BG)
        self.scroll.pack(fill="both", expand=True)
        body = self.scroll.body

        self._build_appearance(body)
        self._build_java(body)
        self._build_memory(body)
        self._build_window(body)
        self._build_args(body)
        self._build_paths(body)
        self._build_integrations(body)
        self._build_stats(body)
        self._build_updates(body)
        self._build_backup(body)
        for var in (self.ram_min, self.ram_max, self.width_var, self.height_var,
                    self.jvm_var, self.game_var, self.java_var):
            var.trace_add("write", lambda *_a: self.after(120, self.save))
        self.custom_res_var.trace_add("write", lambda *_a: self.after(50, self.save))
        self.fullscreen_var.trace_add("write", lambda *_a: self.after(50, self.save))
        self.auto_java_var.trace_add("write", lambda *_a: self.after(50, self.save))

    def _build_appearance(self, parent) -> None:
        body = _card(parent, "Оформление")

        def row_of(label: str) -> tk.Frame:
            row = tk.Frame(body, bg=theme.SURFACE)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=label, bg=theme.SURFACE, fg=theme.DIM, width=13, anchor="w",
                     font=theme.font(9)).pack(side="left")
            return row

        row = row_of("Схема")
        self.scheme_var = tk.StringVar(value="Тёмная")
        widgets.Select(row, textvariable=self.scheme_var, values=["Тёмная", "Светлая"],
                       px_width=150, height=32,
                       on_change=lambda _e=None: self._apply_appearance()).pack(side="left")

        row = row_of("Цвет темы")
        self.accent_var = tk.StringVar(value=theme.ACCENT_TITLES["spark"])
        self.accent_select = widgets.Select(
            row, textvariable=self.accent_var,
            values=list(theme.ACCENT_TITLES.values()) + ["Свой цвет…"],
            px_width=210, height=32,
            on_change=lambda _e=None: self._on_accent_change())
        self.accent_select.pack(side="left")
        self.accent_swatch = tk.Canvas(row, width=22, height=22, bg=theme.SURFACE,
                                       highlightthickness=0, bd=0)
        self.accent_swatch.pack(side="left", padx=(10, 0))
        self.palette_button = widgets.Button(row, "Палитра", self._pick_accent, kind="subtle",
                                             height=30, font_size=8, padx=10)
        self.palette_button.pack(side="left", padx=(8, 0))

        row = row_of("Иконка")
        from iskra import seasons

        self.icon_titles = ["Авто (по сезону)"] + [title for _code, title in seasons.all_titles()]
        self.icon_var = tk.StringVar(value=self.icon_titles[0])
        widgets.Select(row, textvariable=self.icon_var, values=self.icon_titles,
                       px_width=190, height=32,
                       on_change=lambda _e=None: self._on_icon_change()).pack(side="left")

        row = row_of("Снег")
        self.snow_var = tk.BooleanVar(value=True)
        widgets.Checkbox(row, text="Снег поверх окна лаунчера",
                         variable=self.snow_var,
                         command=self._on_snow_toggle).pack(side="left")

        row = row_of("Журнал")
        self.show_journal_var = tk.BooleanVar(value=True)
        widgets.Checkbox(row, text="Показывать журнал на вкладке «Играть»",
                         variable=self.show_journal_var,
                         command=self._on_journal_toggle).pack(side="left")

    def _on_icon_change(self) -> None:
        from iskra import seasons

        title = self.icon_var.get()
        code = next((name for name, label in seasons.TITLES.items() if label == title), "auto")
        ui = self.service.settings.data.setdefault("ui", {})
        ui["icon_season"] = code
        self.service.settings.save()
        season = seasons.resolve(self.service.settings)
        from iskra import icon

        icon.set_window_icon(self.app, icon.SPARK_COLOR, season=season)
        import threading

        threading.Thread(target=seasons.apply_shortcut_icon, args=(season,),
                         daemon=True).start()
        self.app.log(f"Иконка лаунчера: {seasons.TITLES.get(season, season)}", "dim")

    # --- мгновенное применение ------------------------------------------------
    def _on_snow_toggle(self) -> None:
        ui = self.service.settings.data.setdefault("ui", {})
        ui["snow"] = bool(self.snow_var.get())
        self.service.settings.save()
        self.app._apply_snow()

    def _on_journal_toggle(self) -> None:
        ui = self.service.settings.data.setdefault("ui", {})
        ui["show_journal"] = bool(self.show_journal_var.get())
        self.service.settings.save()
        self.app.refresh_ui()

    def _on_accent_change(self) -> None:
        chosen = self.accent_var.get()
        if chosen == "Свой цвет…":
            self._pick_accent()
            return
        self._paint_swatch(theme.ACCENTS.get(
            next((k for k, v in theme.ACCENT_TITLES.items() if v == chosen), "spark"),
            theme.ACCENTS["spark"]))
        self._sync_accent()
        self._apply_appearance()

    def _sync_accent(self) -> None:
        custom = self.accent_var.get() == "Свой цвет…"
        if custom:
            if not self.accent_swatch.winfo_manager():
                self.accent_swatch.pack(side="left", padx=(10, 0))
            if not self.palette_button.winfo_manager():
                self.palette_button.pack(side="left", padx=(8, 0))
        else:
            if self.accent_swatch.winfo_manager():
                self.accent_swatch.pack_forget()
            if self.palette_button.winfo_manager():
                self.palette_button.pack_forget()

    def _apply_appearance(self, debounce: int = 0) -> None:
        """Сохраняет оформление и пересобирает интерфейс."""
        settings = self.service.settings
        appearance_cfg = settings.data.setdefault("appearance", {})
        before = dict(appearance_cfg)
        appearance_cfg["scheme"] = "light" if self.scheme_var.get() == "Светлая" else "dark"
        chosen = self.accent_var.get()
        appearance_cfg["accent"] = ("custom" if chosen == "Свой цвет…" else
                                    next((k for k, v in theme.ACCENT_TITLES.items() if v == chosen),
                                         "spark"))
        appearance_cfg["accent_custom"] = getattr(self, "_custom_accent", "#ff7a45")
        if before == appearance_cfg:
            return
        settings.save()
        self.app.after(debounce or 10, self.app.reload_theme)

    def _paint_swatch(self, color: str) -> None:
        self.accent_swatch.delete("all")
        self.accent_swatch.create_rectangle(1, 1, 21, 21, fill=color, outline=theme.BORDER)

    def _pick_accent(self) -> None:
        from tkinter import colorchooser

        color = colorchooser.askcolor(initialcolor=getattr(self, "_custom_accent", None),
                                      parent=self, title="Цвет темы")[1]
        if color:
            self._custom_accent = color
            self.accent_var.set("Свой цвет…")
            self._paint_swatch(color)
            self._sync_accent()
            self._apply_appearance()

    def _build_java(self, parent) -> None:
        body = _card(parent, "Java")
        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x")
        self.java_var = tk.StringVar()
        self.java_entry = widgets.Entry(row, textvariable=self.java_var, width=52)
        self.java_entry.pack(side="left", fill="x", expand=True)
        widgets.Button(row, "Выбрать", self._pick_java, kind="ghost", height=32,
                       font_size=9).pack(side="left", padx=(8, 0))
        widgets.Button(row, "Авто", self._auto_java, kind="subtle", height=32,
                       font_size=9).pack(side="left", padx=6)

        self.auto_java_var = tk.BooleanVar(value=True)
        widgets.Checkbox(body, text="Скачивать Java автоматически, если подходящей нет",
                         variable=self.auto_java_var).pack(anchor="w", pady=(10, 6))

        self.java_list = tk.Frame(body, bg=theme.SURFACE)
        self.java_list.pack(fill="x")

    def _build_memory(self, parent) -> None:
        body = _card(parent, "Память")
        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x")
        self.ram_min = tk.StringVar()
        self.ram_max = tk.StringVar()

        left = tk.Frame(row, bg=theme.SURFACE)
        left.pack(side="left")
        tk.Label(left, text="Минимум", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(8)).pack(anchor="w")
        widgets.Entry(left, textvariable=self.ram_min, width=8).pack(anchor="w", pady=(4, 0))

        right = tk.Frame(row, bg=theme.SURFACE)
        right.pack(side="left", padx=(16, 0))
        tk.Label(right, text="Максимум", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(8)).pack(anchor="w")
        widgets.Entry(right, textvariable=self.ram_max, width=8).pack(anchor="w", pady=(4, 0))

    def _build_window(self, parent) -> None:
        body = _card(parent, "Окно игры")
        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x")
        self.width_var = tk.StringVar()
        self.height_var = tk.StringVar()
        tk.Label(row, text="Ширина", bg=theme.SURFACE, fg=theme.DIM, font=theme.font(9)).pack(side="left")
        widgets.Entry(row, textvariable=self.width_var, width=8).pack(side="left", padx=(6, 16))
        tk.Label(row, text="Высота", bg=theme.SURFACE, fg=theme.DIM, font=theme.font(9)).pack(side="left")
        widgets.Entry(row, textvariable=self.height_var, width=8).pack(side="left", padx=(6, 16))

        self.custom_res_var = tk.BooleanVar(value=False)
        self.fullscreen_var = tk.BooleanVar(value=False)
        widgets.Checkbox(body, text="Задавать разрешение при запуске",
                         variable=self.custom_res_var).pack(anchor="w", pady=(10, 2))
        widgets.Checkbox(body, text="Запускать в полноэкранном режиме",
                         variable=self.fullscreen_var).pack(anchor="w")

    def _build_args(self, parent) -> None:
        body = _card(parent, "Аргументы запуска")
        tk.Label(body, text="JVM-аргументы", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(9), anchor="w").pack(anchor="w")
        self.jvm_var = tk.StringVar()
        widgets.Entry(body, textvariable=self.jvm_var, width=60).pack(fill="x", pady=(4, 10))
        tk.Label(body, text="Аргументы игры", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(9), anchor="w").pack(anchor="w")
        self.game_var = tk.StringVar()
        widgets.Entry(body, textvariable=self.game_var, width=60).pack(fill="x", pady=(4, 0))

    def _build_paths(self, parent) -> None:
        body = _card(parent, "Папки")
        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x")
        self.path_label = tk.Label(row, text="", bg=theme.SURFACE, fg=theme.MUTED,
                                   font=theme.font(9), anchor="w", justify="left")
        self.path_label.pack(side="left", fill="x", expand=True)
        widgets.Button(row, "Открыть", lambda: open_in_explorer(self.service.paths.data),
                       kind="ghost", height=32, font_size=9).pack(side="left", padx=(8, 0))
        widgets.Button(row, "Сменить", self._change_data_dir, kind="subtle", height=32,
                       font_size=9).pack(side="left", padx=6)

    def _build_backup(self, parent) -> None:
        body = _card(parent, "Резервная копия")
        tk.Label(body, text="Полный архив: программа, config.json, аккаунты, сборки, "
                            "моды, миры, серверы, логи и скачанные версии.",
                 bg=theme.SURFACE, fg=theme.DIM, font=theme.font(8), anchor="w",
                 justify="left", wraplength=620).pack(anchor="w")
        self.full_backup_var = tk.BooleanVar(value=False)
        widgets.Checkbox(body, text="Полный бэкап (включая versions, libraries, assets)",
                         variable=self.full_backup_var,
                         command=self._save_backup_option).pack(anchor="w", pady=(8, 0))

        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x", pady=(10, 0))
        widgets.Button(row, "Сделать полную копию…", self._make_backup, kind="primary",
                       height=34, font_size=9).pack(side="left")
        tk.Label(row, text="файл .zip можно потом скормить установщику",
                 bg=theme.SURFACE, fg=theme.DIM, font=theme.font(8)).pack(side="left", padx=10)

        from iskra import owner

        if owner.is_owner_mode(self.service.settings):
            self._build_block_row(body)

    def _build_block_row(self, body) -> None:
        from iskra import owner

        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x", pady=(12, 0))
        enabled = owner.block_enabled(self.service.settings)
        self.block_button = widgets.Button(
            row,
            "Снять блокировку" if enabled else "Включить «требуется обновление»",
            self._toggle_block, kind="subtle" if enabled else "danger",
            height=32, font_size=9)
        self.block_button.pack(side="left")

    def _toggle_block(self) -> None:
        from iskra import owner
        from tkinter import messagebox

        enabled = owner.block_enabled(self.service.settings)
        if not enabled and not messagebox.askyesno(
                "Блокировка",
                "Включить режим «требуется обновление»?\n"
                "После перезапуска лаунчер покажет экран обновления.",
                parent=self):
            return
        try:
            owner.set_block(self.service.settings, not enabled)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Искра", str(exc), parent=self)
            return
        self.app.log("Режим обновления включён" if not enabled else "Режим обновления снят",
                     "warn" if not enabled else "ok")
        self.block_button.set_text("Снять блокировку" if not enabled
                                   else "Включить «требуется обновление»")
        self.block_button.set_kind("subtle" if not enabled else "danger")

    def _build_updates(self, parent) -> None:
        body = _card(parent, "Обновления")
        self.auto_update_var = tk.BooleanVar(value=True)
        widgets.Checkbox(body, text="Проверять обновления при запуске",
                         variable=self.auto_update_var,
                         command=self._save_updates).pack(anchor="w")

        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="Манифест", bg=theme.SURFACE, fg=theme.DIM, width=13,
                 anchor="w", font=theme.font(9)).pack(side="left")
        self.update_url_var = tk.StringVar()
        widgets.Entry(row, textvariable=self.update_url_var, width=42).pack(side="left")
        widgets.Button(row, "Проверить", lambda: self.app.check_updates(True), kind="ghost",
                       height=30, font_size=9, padx=10).pack(side="left", padx=(8, 0))

        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x", pady=(8, 0))
        widgets.Button(row, "Обновить из файла…", self._update_from_file, kind="subtle",
                       height=32, font_size=9, padx=12).pack(side="left")
        tk.Label(row, text=f"установлена версия {APP_VERSION}", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(8)).pack(side="left", padx=10)

        self.update_state = tk.Label(body, text="", bg=theme.SURFACE, fg=theme.DIM,
                                     font=theme.font(8), anchor="w")
        self.update_state.pack(anchor="w", pady=(6, 0))
        self.update_url_var.trace_add("write", lambda *_a: self.after(400, self._save_updates))

        tk.Label(body, text="Ссылка на version.json (GitHub Releases, свой сервер или файлохранилище). "
                            "Формат: {\"version\": \"1.1.0\", \"url\": \"https://…/Iskra.exe\", "
                            "\"sha1\": \"…\", \"notes\": \"что нового\"}",
                 bg=theme.SURFACE, fg=theme.DIM, font=theme.font(8), anchor="w",
                 justify="left", wraplength=620).pack(anchor="w", pady=(8, 0))

    def _update_from_file(self) -> None:
        from iskra import update

        if not update.can_apply():
            self.update_state.configure(
                text="Обновление возможно только в установленной версии (Iskra.exe).", fg=theme.YELLOW)
            return
        self.app.update_from_file(None)

    def _save_backup_option(self) -> None:
        self.service.settings.data.setdefault("backup", {})["full"] = bool(
            self.full_backup_var.get())
        self.service.settings.save()

    def _make_backup(self) -> None:
        from tkinter import filedialog

        from iskra import backup

        target = filedialog.asksaveasfilename(
            title="Куда сохранить копию", defaultextension=".zip",
            initialfile=backup.default_name(),
            filetypes=[("Архив Искры", "*.zip"), ("Все файлы", "*.*")])
        if not target:
            return
        service = self.service

        def job(progress, token):
            def report(done, total, current):
                progress.set_stage("Резервная копия", f"{done} из {total}")
                progress.emit(force=(done == total))

            return backup.create_backup(service, target, on_progress=report)

        def done(path):
            size = path.stat().st_size / 1048576 if path.exists() else 0
            self.app.log(f"Копия сохранена: {path} ({size:.0f} МБ)", "ok")
            messagebox.showinfo("Искра", f"Копия сохранена:\n{path}\n{size:.0f} МБ")

        def failed(exc):
            self.app.log(f"Копия не создана: {exc}", "error")
            messagebox.showerror("Искра", f"Не удалось сделать копию:\n{exc}")

        self.app.run_job("Резервная копия", job, on_done=done, on_error=failed)

    def _save_updates(self) -> None:
        settings = self.service.settings
        box = settings.data.setdefault("updates", {})
        box["auto"] = bool(self.auto_update_var.get())
        box["url"] = self.update_url_var.get().strip()
        settings.save()

    def _build_stats(self, parent) -> None:
        body = _card(parent, "Статистика")
        self.stats_total = tk.Label(body, text="", bg=theme.SURFACE, fg=theme.TEXT,
                                    font=theme.font(10, "bold"), anchor="w")
        self.stats_total.pack(anchor="w")
        self.stats_lines = tk.Label(body, text="", bg=theme.SURFACE, fg=theme.MUTED,
                                    font=theme.font(9), anchor="w", justify="left")
        self.stats_lines.pack(anchor="w", pady=(6, 0))
        widgets.Button(body, "Сбросить статистику", self._reset_stats, kind="subtle",
                       height=30, font_size=9, padx=12).pack(anchor="w", pady=(10, 0))

    def _reset_stats(self) -> None:
        from tkinter import messagebox

        if not messagebox.askyesno("Статистика", "Обнулить счётчик наигранного времени?",
                                   parent=self):
            return
        self.app.stats.reset()
        self.refresh()
        self.app.log("Статистика обнулена", "dim")

    def _build_integrations(self, parent) -> None:
        body = _card(parent, "Интеграции")
        self.discord_var = tk.BooleanVar(value=True)
        widgets.Checkbox(body, text="Discord: показывать, что я играю в лаунчере",
                         variable=self.discord_var,
                         command=self._save_integrations).pack(anchor="w")

        row = tk.Frame(body, bg=theme.SURFACE)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="Client ID", bg=theme.SURFACE, fg=theme.DIM, width=13,
                 anchor="w", font=theme.font(9)).pack(side="left")
        self.discord_id_var = tk.StringVar()
        widgets.Entry(row, textvariable=self.discord_id_var, width=24).pack(side="left")
        self.discord_id_var.trace_add("write", lambda *_a: self.after(300, self._save_integrations))

        self.tray_var = tk.BooleanVar(value=False)
        if getattr(self, "_tray_supported", True):
            widgets.Checkbox(body, text="Сворачивать в трей, если нет сессий",
                             variable=self.tray_var,
                             command=self._save_integrations).pack(anchor="w", pady=(10, 0))

        self.crash_dialog_var = tk.BooleanVar(value=True)
        widgets.Checkbox(body, text="Показывать разбор крашей после падения игры",
                         variable=self.crash_dialog_var,
                         command=self._save_integrations).pack(anchor="w", pady=(10, 0))

        tk.Label(body, text="ID приложения из Discord Developer Portal (Application ID). "
                            "Как приложение назовёшь — так и будет написано: «играет в …».",
                 bg=theme.SURFACE, fg=theme.DIM, font=theme.font(8), anchor="w",
                 justify="left", wraplength=620).pack(anchor="w", pady=(8, 0))
        self.discord_state = tk.Label(body, text="", bg=theme.SURFACE, fg=theme.MUTED,
                                      font=theme.font(8), anchor="w")
        self.discord_state.pack(anchor="w", pady=(4, 0))

    def _save_integrations(self) -> None:
        settings = self.service.settings
        box = settings.data.setdefault("integrations", {})
        box["discord"] = bool(self.discord_var.get())
        box["discord_client_id"] = self.discord_id_var.get().strip()
        ui = settings.data.setdefault("ui", {})
        ui["crash_dialog"] = bool(self.crash_dialog_var.get())
        ui["tray"] = bool(self.tray_var.get())
        settings.save()
        if box["discord"] and box["discord_client_id"]:
            self.discord_state.configure(
                text="Включено — активность обновится в течение пары секунд.", fg=theme.GREEN)
        else:
            self.discord_state.configure(
                text="Выключено: нужен Client ID, иначе Discord ничего не покажет.", fg=theme.DIM)

    # --- данные ---------------------------------------------------------------
    def on_show(self) -> None:
        self.refresh()
        self.scroll.to_top()

    def refresh(self) -> None:
        settings = self.service.settings

        if getattr(self, "full_backup_var", None) is not None:
            self.full_backup_var.set(bool((settings.data.get("backup") or {}).get("full", False)))
        self.java_var.set(str(settings.java.get("path") or ""))
        self.auto_java_var.set(bool(settings.java.get("auto", True)))
        self.ram_min.set(str(settings.launch.get("ram_min_mb") or 1024))
        self.ram_max.set(str(settings.launch.get("ram_max_mb") or 4096))
        self.width_var.set(str(settings.launch.get("width") or 1280))
        self.height_var.set(str(settings.launch.get("height") or 720))
        self.custom_res_var.set(bool(settings.launch.get("custom_resolution")))
        self.fullscreen_var.set(bool(settings.launch.get("fullscreen")))
        self.jvm_var.set(str(settings.launch.get("jvm_args") or ""))
        self.game_var.set(str(settings.launch.get("game_args") or ""))
        self.path_label.configure(text=str(self.service.paths.data))

        appearance_cfg = settings.data.get("appearance", {}) or {}
        scheme = str(appearance_cfg.get("scheme") or "dark")
        self.scheme_var.set("Светлая" if scheme == "light" else "Тёмная")
        try:
            from iskra import seasons

            choice = str(((settings.data.get("ui") or {})).get("icon_season") or "auto")
            label = ("Авто (по сезону)" if choice == "auto"
                     else seasons.TITLES.get(choice, "Авто (по сезону)"))
            if hasattr(self, "icon_var") and self.icon_var.get() != label:
                self.icon_var.set(label)
        except Exception:  # noqa: BLE001
            pass
        accent_key = str(appearance_cfg.get("accent") or "spark")
        self._custom_accent = str(appearance_cfg.get("accent_custom") or theme.ACCENTS["spark"])
        if accent_key == "custom":
            self.accent_var.set("Свой цвет…")
            self._paint_swatch(self._custom_accent)
        else:
            self.accent_var.set(theme.ACCENT_TITLES.get(accent_key, theme.ACCENT_TITLES["spark"]))
            self._paint_swatch(theme.ACCENTS.get(accent_key, theme.ACCENTS["spark"]))
        self._sync_accent()
        updates = settings.data.get("updates", {}) or {}
        self.auto_update_var.set(bool(updates.get("auto", True)))
        self.update_url_var.set(str(updates.get("url", "") or ""))
        ui_now = settings.data.get("ui") or {}
        self.crash_dialog_var.set(bool(ui_now.get("crash_dialog", True)))
        self.tray_var.set(bool(ui_now.get("tray", False)))
        integrations = settings.data.get("integrations", {}) or {}
        self.discord_var.set(bool(integrations.get("discord", True)))
        self.discord_id_var.set(str(integrations.get("discord_client_id", "") or ""))
        if self.discord_var.get() and str(integrations.get("discord_client_id", "") or "").strip():
            self.discord_state.configure(text="Включено — активность обновится в течение пары секунд.",
                                         fg=theme.GREEN)
        else:
            self.discord_state.configure(text="Выключено: нужен Client ID, иначе Discord не покажет игру.",
                                         fg=theme.DIM)

        from iskra.stats import human_duration

        stats = self.app.stats
        total = self.app.live_seconds()
        if total:
            self.stats_total.configure(text=f"Всего наиграно: {human_duration(total)}")
            top = stats.top_live(3)
            lines = [f"• {name} — {human_duration(seconds)}" for name, seconds in top if seconds >= 60]
            if lines:
                self.stats_lines.configure(text="\n".join(lines))
            else:
                self.stats_lines.configure(text="Сборки ещё не набирали время.")
        else:
            self.stats_total.configure(text="Всего наиграно: 0")
            self.stats_lines.configure(text="Пока нет данных — запусти любую сборку.")

        ui_cfg = settings.data.get("ui", {}) or {}
        self.show_journal_var.set(bool(ui_cfg.get("show_journal", True)))
        self.snow_var.set(bool(ui_cfg.get("snow", True)))
        self._render_java_list()

    def update_clock(self) -> None:
        if getattr(self, "stats_total", None) is None:
            return
        from iskra.stats import human_duration

        total = self.app.live_seconds()
        if total:
            self.stats_total.configure(text=f"Всего наиграно: {human_duration(total)}")
            lines = [f"• {name} — {human_duration(seconds)}"
                     for name, seconds in self.app.stats.top_live(3)]
            if lines:
                self.stats_lines.configure(text="\n".join(lines))

    def _render_java_list(self) -> None:
        for child in self.java_list.winfo_children():
            child.destroy()
        cached = getattr(self.service.java, "_detected", None)
        if cached is None:
            tk.Label(self.java_list, text="Ищу Java…", bg=theme.SURFACE, fg=theme.DIM,
                     font=theme.font(9), anchor="w").pack(anchor="w")
            if not getattr(self, "_java_loading", False):
                self._java_loading = True
                import threading

                def work() -> None:
                    try:
                        result = self.service.java.detect()
                    except Exception:  # noqa: BLE001
                        result = []
                    try:
                        self.app.post(self._java_ready, result)
                    except Exception:  # noqa: BLE001
                        pass

                threading.Thread(target=work, daemon=True, name="java-detect").start()
            return
        self._show_java_rows(cached)

    def _java_ready(self, result) -> None:
        self._java_loading = False
        try:
            if self.java_list.winfo_exists():
                self._show_java_rows(result or [])
        except tk.TclError:
            pass

    def _show_java_rows(self, detected) -> None:
        for child in self.java_list.winfo_children():
            child.destroy()
        if not detected:
            tk.Label(self.java_list, text="Java не найдена — поставь JDK 21 или включи автозагрузку",
                     bg=theme.SURFACE, fg=theme.YELLOW, font=theme.font(9), anchor="w").pack(anchor="w")
            return
        for info in detected[:6]:
            row = tk.Frame(self.java_list, bg=theme.SURFACE)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"Java {info['major']:<3} {info['version']:<16} {info['source']}",
                     bg=theme.SURFACE, fg=theme.MUTED, font=theme.mono(8),
                     anchor="w").pack(side="left", pady=4)
            widgets.Button(row, "использовать",
                           lambda path=info["path"]: self._use_java(path),
                           kind="ghost", height=26, width=110, font_size=8, padx=0).pack(side="right")

    # --- действия ---------------------------------------------------------------
    def _pick_java(self) -> None:
        path = filedialog.askopenfilename(title="java.exe", filetypes=[("Java", "java.exe"),
                                                                      ("Все файлы", "*.*")])
        if path:
            self.java_var.set(path)

    def _auto_java(self) -> None:
        self.java_var.set("")

    def _use_java(self, path: str) -> None:
        self.java_var.set(path)
        self.save()

    def _change_data_dir(self) -> None:
        path = filedialog.askdirectory(title="Папка данных лаунчера")
        if path:
            self.service.settings.set_data_dir(path)
            self.service.settings.save()
            self.service.paths = self.service.settings.paths.ensure()
            self.service.meta.paths = self.service.paths
            self.service.instances.paths = self.service.paths
            self.refresh()
            self.app.log(f"Папка данных: {path}", "warn")

    def _reset(self) -> None:
        settings = self.service.settings
        settings.data["launch"] = dict(settings.data["launch"])
        for key, value in (("ram_min_mb", 1024), ("ram_max_mb", 4096), ("width", 1280),
                           ("height", 720), ("jvm_args", ""), ("game_args", "")):
            settings.launch[key] = value
        settings.launch["custom_resolution"] = False
        settings.launch["fullscreen"] = False
        settings.save()
        self.refresh()

    def save(self) -> None:
        settings = self.service.settings
        try:
            ram_min = max(512, int(self.ram_min.get() or 1024))
            ram_max = max(ram_min, int(self.ram_max.get() or 4096))
        except ValueError:
            return
        try:
            width = max(640, int(self.width_var.get() or 1280))
            height = max(480, int(self.height_var.get() or 720))
        except ValueError:
            return
        settings.java["path"] = self.java_var.get().strip()
        settings.java["auto"] = bool(self.auto_java_var.get())
        settings.launch["ram_min_mb"] = ram_min
        settings.launch["ram_max_mb"] = ram_max
        settings.launch["width"] = width
        settings.launch["height"] = height
        settings.launch["custom_resolution"] = bool(self.custom_res_var.get())
        settings.launch["fullscreen"] = bool(self.fullscreen_var.get())
        settings.launch["jvm_args"] = self.jvm_var.get().strip()
        settings.launch["game_args"] = self.game_var.get().strip()
        settings.save()

