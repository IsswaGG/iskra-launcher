"""Страница «Сборки»: инстансы, импорт/экспорт, диалог создания."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from iskra import loaders
from iskra.util import human_size, open_in_explorer

from .. import chrome, theme, widgets

LOADER_TITLES = {"vanilla": "Vanilla", "fabric": "Fabric", "quilt": "Quilt",
                 "forge": "Forge", "neoforge": "NeoForge"}


class InstancesPage(tk.Frame):
    page_title = "Сборки"
    page_subtitle = ""

    def __init__(self, master, app) -> None:
        super().__init__(master, bg=theme.BG)
        self.app = app
        self._build()

    def _build(self) -> None:
        toolbar = tk.Frame(self, bg=theme.BG)
        toolbar.pack(fill="x", pady=(0, 12))
        widgets.Button(toolbar, "Новая сборка", self._new_instance, kind="primary",
                       height=36, font_size=10).pack(side="left")
        widgets.Button(toolbar, "Импорт .mrpack", self._import, kind="ghost",
                       height=36, font_size=10).pack(side="left", padx=8)
        widgets.Button(toolbar, "Обновить", self.refresh, kind="subtle",
                       height=36, font_size=10).pack(side="left")
        self.counter = tk.Label(toolbar, text="", bg=theme.BG, fg=theme.DIM, font=theme.font(9))
        self.counter.pack(side="right")

        search_row = tk.Frame(self, bg=theme.BG)
        search_row.pack(fill="x", pady=(0, 10))
        self.search_var = tk.StringVar()
        self.search_entry = widgets.Entry(search_row, textvariable=self.search_var, width=32,
                                          icon=True)
        self.search_entry.pack(fill="x")
        self.search_var.trace_add("write", lambda *_a: self.refresh())

        self.scroll = widgets.ScrollFrame(self, bg=theme.BG)
        self.scroll.pack(fill="both", expand=True)

    # --- данные --------------------------------------------------------------
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        for child in self.scroll.body.winfo_children():
            child.destroy()
        query = self.search_var.get().strip().lower() if getattr(self, "search_var", None) else ""
        instances = self.app.service.visible_instances()
        if query:
            instances = [
                item for item in instances
                if query in item.name.lower()
                or query in str(item.mc_version).lower()
                or query in str(item.version_id).lower()
                or query in str(item.loader).lower()
            ]
        from iskra.stats import human_duration

        total = self.app.live_seconds()
        counter = f"сборок: {len(instances)}"
        if total:
            counter += f" · всего наиграно {human_duration(total)}"
        self.counter.configure(text=counter)
        if not instances:
            if query:
                card = widgets.Card(self.scroll.body, pad=24)
                card.pack(fill="x")
                tk.Label(card.body, text="Ничего не найдено", bg=theme.SURFACE,
                         fg=theme.TEXT, font=theme.font(15, "bold"), anchor="w").pack(anchor="w")
                tk.Label(card.body, text="Попробуй другой запрос или очисти поле поиска.",
                         bg=theme.SURFACE, fg=theme.MUTED, font=theme.font(10),
                         anchor="w").pack(anchor="w", pady=(6, 0))
                return
            self._empty_state()
            return
        for instance in instances:
            self._make_card(instance)

    def _empty_state(self) -> None:
        card = widgets.Card(self.scroll.body, pad=26)
        card.pack(fill="x")
        tk.Label(card.body, text="Пока ни одной сборки", bg=theme.SURFACE, fg=theme.TEXT,
                 font=theme.font(15, "bold"), anchor="w").pack(anchor="w")
        tk.Label(card.body,
                 text="Сборка — это отдельная папка с модами, мирами и настройками.\n"
                      "Создай её под нужную версию и загрузчик.",
                 bg=theme.SURFACE, fg=theme.MUTED, font=theme.font(10), anchor="w",
                 justify="left").pack(anchor="w", pady=(6, 14))
        widgets.Button(card.body, "Создать сборку", self._new_instance, kind="primary",
                       height=38).pack(anchor="w")

    @staticmethod
    def _highlight_name(parent, text: str, query: str) -> None:
        """Имя сборки с подсветкой совпадения без разрывов между буквами."""
        font = theme.font(13, "bold")
        try:
            measure = tkfont.Font(font=font)
            width = measure.measure(text) + 8
            height = measure.metrics("linespace") + 6
        except tk.TclError:
            measure = None
            width = len(text) * 9 + 8
            height = 26
        canvas = tk.Canvas(parent, width=width, height=height, bg=theme.SURFACE,
                           highlightthickness=0, bd=0)
        canvas.pack(side="left")
        middle = height / 2
        index = text.lower().find(query) if query else -1
        if index < 0 or measure is None:
            canvas.create_text(2, middle, anchor="w", text=text, fill=theme.TEXT, font=font)
            return
        before = text[:index]
        match = text[index:index + len(query)]
        after = text[index + len(query):]
        x = 2.0
        if before:
            canvas.create_text(x, middle, anchor="w", text=before, fill=theme.TEXT, font=font)
            x += measure.measure(before)
        match_width = measure.measure(match)
        canvas.create_rectangle(x - 1, 2, x + match_width + 1, height - 2,
                                fill=theme.ACCENT, outline="")
        canvas.create_text(x, middle, anchor="w", text=match,
                           fill=theme.ACCENT_TEXT, font=font)
        x += match_width
        if after:
            canvas.create_text(x, middle, anchor="w", text=after, fill=theme.TEXT, font=font)

    def update_clock(self) -> None:
        if getattr(self, "counter", None) is None:
            return
        from iskra.stats import human_duration

        count = len(self.app.service.visible_instances())
        total = self.app.live_seconds()
        counter = f"сборок: {count}"
        if total:
            counter += f" · всего наиграно {human_duration(total)}"
        try:
            self.counter.configure(text=counter)
        except tk.TclError:
            pass

    def _make_card(self, instance) -> None:
        card = widgets.Card(self.scroll.body, pad=16)
        card.pack(fill="x", pady=5)
        row = tk.Frame(card.body, bg=theme.SURFACE)
        row.pack(fill="x")

        left = tk.Frame(row, bg=theme.SURFACE)
        left.pack(side="left", fill="both", expand=True)
        title = tk.Frame(left, bg=theme.SURFACE)
        title.pack(fill="x")
        from iskra.naming import CARD_NAME, fit

        self._highlight_name(title, fit(instance.name, CARD_NAME),
                             self.search_var.get().strip().lower()
                             if getattr(self, "search_var", None) else "")
        loader_title = LOADER_TITLES.get(instance.loader, instance.loader)
        widgets.Badge(title, loader_title, fg=theme.BLUE,
                      bg=theme.mix(theme.SURFACE, theme.BLUE, 0.16),
                      size=8).pack(side="left", padx=(8, 0))
        installed = self.app.service.meta.is_installed(instance.version_id)
        if not installed:
            widgets.Badge(title, "версия не установлена", fg=theme.YELLOW,
                          bg=theme.mix(theme.SURFACE, theme.YELLOW, 0.14),
                          size=8).pack(side="left", padx=(8, 0))

        from iskra.naming import version_badge

        version_text = version_badge(instance.version_id, instance.mc_version)
        if version_text != instance.name and instance.name not in version_text.split():
            widgets.Badge(title, version_text, fg=theme.MUTED,
                          bg=theme.mix(theme.SURFACE, theme.MUTED, 0.14),
                          size=8).pack(side="left", padx=(8, 0))
        mods = instance.list_mods()
        enabled = sum(1 for mod in mods if mod["enabled"])
        count = self.app.running_count_for(instance.id)
        from iskra.stats import human_duration

        played = self.app.stats.instance_seconds(instance.id)
        launches = self.app.stats.launches(instance.id)
        info = f"модов: {enabled} из {len(mods)}"
        if played >= 60:
            info += f" · наиграно {human_duration(played)}"
        if launches:
            info += f" · запусков {launches}"
        tk.Label(left, text=info, bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(8), anchor="w").pack(anchor="w")
        if count:
            tk.Label(left, text=f"запущено клиентов: {count}", bg=theme.SURFACE, fg=theme.GREEN,
                     font=theme.font(8, "bold"), anchor="w").pack(anchor="w")

        right = tk.Frame(row, bg=theme.SURFACE)
        right.pack(side="right")
        widgets.Button(right, "Остановить" if count else "Играть",
                       lambda i=instance: self._play_card(i),
                       kind="danger" if count else "primary",
                       height=34, width=110, font_size=9).pack(side="left")
        widgets.Button(right, "Моды", lambda i=instance: self._open_mods(i), kind="ghost",
                       height=34, font_size=9).pack(side="left", padx=6)
        widgets.Button(right, "⋯", lambda i=instance, b=None: self._menu(i), kind="subtle",
                       width=38, height=34, font_size=12, padx=0).pack(side="left")

    # --- меню -----------------------------------------------------------------
    def _menu(self, instance) -> None:
        items = [
            ("Открыть папку", lambda: open_in_explorer(instance.game_dir)),
            ("Моды", lambda: self._open_mods(instance)),
            None,
            ("Переименовать", lambda: self._rename(instance)),
            ("Дублировать", lambda: self._duplicate(instance)),
            ("Экспорт в .mrpack", lambda: self._export(instance)),
            ("Сделать бэкап миров", lambda: self._backup(instance)),
            None,
            ("Проверить файлы", lambda: self._verify_files(instance)),
            ("Тест: испортить файлы", lambda: self._break_test(instance)),
            ("Починить сборку", lambda: self._repair_files(instance)),
            None,
            ("Сохранить настройки сборки", lambda: self._save_settings(instance)),
            ("Восстановить настройки", lambda: self._restore_settings(instance)),
            ("Открыть папку бэкапов",
             lambda: open_in_explorer(self.app.service.paths.data / "backups")),
            None,
            ("Удалить", lambda: self._delete(instance)),
        ]
        chrome.show_popup(self, self.winfo_pointerx(), self.winfo_pointery(), items)

    def _play_card(self, instance) -> None:
        if self.app.running_count:
            self.app.stop_all()
        else:
            self.app.launch_instance(instance)

    def _open_mods(self, instance) -> None:
        from .dialogs import open_mods_dialog
        open_mods_dialog(self.app, instance)

    def _new_instance(self) -> None:
        NewInstanceDialog(self.app)

    def _import(self) -> None:
        path = filedialog.askopenfilename(title="Импорт модпака",
                                          filetypes=[("Modrinth modpack", "*.mrpack"),
                                                     ("Все файлы", "*.*")])
        if not path:
            return
        service = self.app.service

        def work(progress, token):
            return service.import_mrpack(path, progress, token)

        self.app.run_job(f"Импорт {Path(path).name}", work,
                         on_done=lambda instance: self._after_change(instance))

    def _rename(self, instance) -> None:
        from tkinter import simpledialog

        from iskra.naming import MAX_NAME, clean_name

        value = simpledialog.askstring(
            "Переименовать", f"Новое название (до {MAX_NAME} символов):",
            initialvalue=instance.name, parent=self)
        if not value:
            return
        instance.name = clean_name(value)
        instance.save()
        self.app.refresh_ui()
        self.refresh()

    def _duplicate(self, instance) -> None:
        copy = self.app.service.instances.duplicate(instance.id)
        if copy is not None:
            self.app.log(f"Создана копия «{copy.name}»", "ok")
        self.app.refresh_ui()
        self.refresh()

    def _export(self, instance) -> None:
        path = filedialog.asksaveasfilename(title="Экспорт сборки", defaultextension=".mrpack",
                                            initialfile=f"{instance.name}.mrpack",
                                            filetypes=[("Modrinth modpack", "*.mrpack")])
        if not path:
            return
        try:
            result = self.app.service.export_instance(instance, path)
            self.app.log(f"Сборка экспортирована: {result}", "ok")
            messagebox.showinfo("Искра", f"Сохранено: {result}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Искра", str(exc))

    def _break_test(self, instance) -> None:
        from tkinter import messagebox

        if not messagebox.askyesno(
                "Тест проверки",
                "Удалить и обрезать два файла ресурсов этой версии?\n\n"
                "Потом нажми «Проверить файлы» — увидишь битые, "
                "а кнопка «Починить» вернёт их обратно.",
                parent=self):
            return
        try:
            broken = self.app.service.break_files_for_test(instance.version_id)
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"Не удалось испортить файлы: {exc}", "error")
            return
        if not broken:
            self.app.log("Нечего портить — файлы ресурсов не найдены", "warn")
            return
        self.app.log(f"Для теста испорчено файлов: {len(broken)}", "warn")
        for name in broken:
            self.app.log(f"  · {name}", "dim")
        self.app.log("Теперь: ⋯ → «Проверить файлы», потом «Починить»", "info")

    def _verify_files(self, instance) -> None:
        vid = instance.version_id

        def job(progress, token):
            return self.app.service.verify_version(vid, quick=True, progress=progress, token=token)

        self.app.run_job(f"Проверка «{instance.name}»", job,
                         on_done=lambda report: self._report(instance, report),
                         on_error=lambda exc: self.app.log(str(exc), "error"))

    def _repair_files(self, instance) -> None:
        vid = instance.version_id

        def job(progress, token):
            return self.app.service.repair_version(vid, progress=progress, token=token)

        self.app.run_job(f"Починка «{instance.name}»", job,
                         on_done=lambda report: self._report(instance, report),
                         on_error=lambda exc: self.app.log(str(exc), "error"))

    def _report(self, instance, report) -> None:
        from .dialogs import show_report

        self.app.log(f"{instance.name}: {report.summary()}",
                     "ok" if report.ok else "warn")
        show_report(self.app, report,
                    on_repair=lambda: self._repair_files(instance))

    def _save_settings(self, instance) -> None:
        snap = self.app.service.backup_settings(instance)
        if snap:
            self.app.log(f"Настройки сборки сохранены: {snap.name}", "ok")
        else:
            self.app.log("Нечего сохранять — в сборке нет файлов настроек", "warn")

    def _restore_settings(self, instance) -> None:
        from tkinter import messagebox

        snapshots = self.app.service.settings_snapshots(instance)
        if not snapshots:
            messagebox.showinfo("Настройки",
                                "Снимков пока нет — они создаются при каждом запуске игры.",
                                parent=self)
            return
        latest = snapshots[0]
        when = f"{latest.name[:4]}-{latest.name[4:6]}-{latest.name[6:8]} " \
               f"{latest.name[9:11]}:{latest.name[11:13]}"
        if not messagebox.askyesno("Настройки",
                                   f"Вернуть настройки из снимка {when}?\n"
                                   f"Текущие options.txt и servers.dat будут заменены.",
                                   parent=self):
            return
        count = self.app.service.restore_settings(instance, latest)
        self.app.log(f"Настройки сборки восстановлены ({count} файлов)", "ok")

    def _backup(self, instance) -> None:
        self.app.log(f"Бэкап «{instance.name}»…", "info")

        def work():
            try:
                path = self.app.service.backup_instance(instance)
                self.app.post(self._backup_done, path, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._backup_done, None, exc)

        threading.Thread(target=work, daemon=True).start()

    def _backup_done(self, path, error) -> None:
        if error is not None:
            messagebox.showerror("Бэкап", str(error))
            return
        self.app.log(f"Бэкап готов: {path}", "ok")
        messagebox.showinfo("Бэкап", f"Сохранено:\n{path}")

    def _delete(self, instance) -> None:
        if not messagebox.askyesno("Удалить сборку",
                                   f"Удалить «{instance.name}» вместе с модами и мирами?"):
            return
        self.app.service.instances.delete(instance.id)
        if self.app.service.settings.data.get("last_instance") == instance.id:
            self.app.service.settings.data["last_instance"] = ""
            self.app.service.settings.save()
        self.app.log(f"Сборка «{instance.name}» удалена", "warn")
        self.app.refresh_ui()
        self.refresh()

    def _after_change(self, instance) -> None:
        if hasattr(instance, "id"):
            self.app.select_instance(instance.id)
            self.app.log(f"Сборка «{instance.name}» готова", "ok")
        self.app.refresh_ui()
        self.refresh()


class NewInstanceDialog(tk.Toplevel):
    def __init__(self, app, preset_version: str = "", preset_loader: str = "vanilla") -> None:
        super().__init__(app)
        self.app = app
        self.service = app.service
        self.title("Новая сборка")
        self.configure(bg=theme.BG)
        self.geometry("560x430")
        self.resizable(False, False)
        self.transient(app)
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self._loader_versions: list[str] = []
        self._build(preset_version, preset_loader)
        self.after(80, self._load_versions)

    def _build(self, preset_version: str, preset_loader: str) -> None:
        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(body, text="Новая сборка", bg=theme.BG, fg=theme.TEXT,
                 font=theme.font(16, "bold"), anchor="w").pack(anchor="w")
        tk.Label(body, text="Название, версия Minecraft и загрузчик модов.",
                 bg=theme.BG, fg=theme.DIM, font=theme.font(9), anchor="w").pack(anchor="w", pady=(2, 16))

        tk.Label(body, text="Название", bg=theme.BG, fg=theme.MUTED,
                 font=theme.font(9), anchor="w").pack(anchor="w")
        from iskra.naming import MAX_NAME

        self.name_var = tk.StringVar(value="Моя сборка")
        widgets.Entry(body, textvariable=self.name_var, width=44).pack(fill="x", pady=(4, 0))
        tk.Label(body, text=f"до {MAX_NAME} символов", bg=theme.BG, fg=theme.DIM,
                 font=theme.font(8), anchor="w").pack(anchor="w", pady=(3, 12))
        self.name_var.trace_add("write", self._limit_name)

        row = tk.Frame(body, bg=theme.BG)
        row.pack(fill="x")
        left = tk.Frame(row, bg=theme.BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="Версия Minecraft", bg=theme.BG, fg=theme.MUTED,
                 font=theme.font(9), anchor="w").pack(anchor="w")
        self.version_var = tk.StringVar(value=preset_version or "1.21.8")
        self.version_box = widgets.Select(left, textvariable=self.version_var,
                                          width=22, height=34)
        self.version_box.pack(fill="x", pady=(4, 0))
        self.version_box.bind("<<ComboboxSelected>>", lambda _e=None: self._load_loader_versions())

        right = tk.Frame(row, bg=theme.BG)
        right.pack(side="left", fill="x", expand=True, padx=(14, 0))
        tk.Label(right, text="Загрузчик", bg=theme.BG, fg=theme.MUTED,
                 font=theme.font(9), anchor="w").pack(anchor="w")
        self.loader_var = tk.StringVar(value=LOADER_TITLES.get(preset_loader, "Vanilla"))
        self.loader_box = widgets.Select(right, textvariable=self.loader_var,
                                         values=["Vanilla", "Fabric", "Quilt", "Forge", "NeoForge"],
                                         width=20, height=34)
        self.loader_box.pack(fill="x", pady=(4, 0))
        self.loader_box.bind("<<ComboboxSelected>>", lambda _e=None: self._load_loader_versions())

        tk.Label(body, text="Версия загрузчика", bg=theme.BG, fg=theme.MUTED,
                 font=theme.font(9), anchor="w").pack(anchor="w", pady=(12, 0))
        self.loader_version_var = tk.StringVar(value="последняя")
        self.loader_version_box = widgets.Select(body, textvariable=self.loader_version_var,
                                                 values=["последняя"], height=34, px_width=520)
        self.loader_version_box.pack(fill="x", pady=(4, 0))

        self.hint = tk.Label(body, text="", bg=theme.BG, fg=theme.DIM, font=theme.font(9),
                             anchor="w", justify="left", wraplength=500)
        self.hint.pack(anchor="w", pady=(10, 0))

        buttons = tk.Frame(body, bg=theme.BG)
        buttons.pack(side="bottom", fill="x", pady=(18, 0))
        widgets.Button(buttons, "Отмена", self._cancel, kind="subtle", height=38).pack(side="left")
        self.create_button = widgets.Button(buttons, "Создать", self._create, kind="primary",
                                            height=38, width=150)
        self.create_button.pack(side="right")

    # --- данные ---------------------------------------------------------------
    def _limit_name(self, *_args) -> None:
        from iskra.naming import MAX_NAME

        value = self.name_var.get()
        if len(value) > MAX_NAME:
            self.name_var.set(value[:MAX_NAME])

    def _load_versions(self) -> None:
        installed = self.service.installed_versions()

        def work():
            try:
                items = self.service.meta.versions()[:120]
                values = [str(item["id"]) for item in items]
                self.app.post(self._on_versions, installed + values, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._on_versions, installed, exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_versions(self, values, error) -> None:
        if not self.winfo_exists():
            return
        unique = []
        for value in values:
            if value and value not in unique:
                unique.append(value)
        self.version_box.configure(values=unique)
        if not self.version_var.get() and unique:
            self.version_var.set(unique[0])
        self._load_loader_versions()

    def _loader_key(self) -> str:
        name = self.loader_var.get().lower()
        return {"vanilla": "vanilla", "fabric": "fabric", "quilt": "quilt",
                "forge": "forge", "neoforge": "neoforge"}.get(name, "vanilla")

    def _load_loader_versions(self) -> None:
        kind = self._loader_key()
        game = self.version_var.get().strip()
        if kind == "vanilla" or not game:
            self.loader_version_box.configure(values=["последняя"])
            self.loader_version_var.set("последняя")
            self.hint.configure(text="")
            return
        self.loader_version_box.configure(values=["загрузка…"])
        self.loader_version_var.set("загрузка…")
        net = self.service.net

        def work():
            try:
                if kind == "fabric":
                    values = [item["version"] for item in loaders.fabric_loaders(net, game)]
                elif kind == "quilt":
                    values = [item["version"] for item in loaders.quilt_loaders(net, game)]
                elif kind == "forge":
                    values = loaders.forge_versions(net, game)
                else:
                    values = loaders.neoforge_versions(net, game)
                self.app.post(self._on_loader_list, values, None)
            except Exception as exc:  # noqa: BLE001
                self.app.post(self._on_loader_list, [], exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_loader_list(self, values, error) -> None:
        if not self.winfo_exists():
            return
        self._loader_versions = values
        if error is not None or not values:
            self.loader_version_box.configure(values=["последняя"])
            self.loader_version_var.set("последняя")
            self.hint.configure(text="Для выбранной версии загрузчик не найден — будет Vanilla")
            return
        self.loader_version_box.configure(values=["последняя"] + values)
        self.loader_version_var.set("последняя")
        self.hint.configure(text=f"Доступно версий загрузчика: {len(values)}")

    # --- действия ---------------------------------------------------------------
    def _cancel(self) -> None:
        self.destroy()

    def _create(self) -> None:
        name = self.name_var.get().strip() or "Моя сборка"
        game = self.version_var.get().strip()
        if not game:
            messagebox.showwarning("Искра", "Укажи версию Minecraft", parent=self)
            return
        kind = self._loader_key()
        loader_version = self.loader_version_var.get()
        if loader_version in ("последняя", "загрузка…"):
            loader_version = ""
        self.create_button.set_enabled(False)
        self.hint.configure(text="Создаю сборку и качаю файлы…")
        service = self.service
        app = self.app

        def work(progress, token):
            return service.create_instance(name, game, kind, loader_version, progress, token)

        def done(result):
            if isinstance(result, Exception):
                if self.winfo_exists():
                    self.create_button.set_enabled(True)
                    self.hint.configure(text=f"Ошибка: {result}")
                return
            if self.winfo_exists():
                self.destroy()
            app.select_instance(result.id)
            app.log(f"Сборка «{result.name}» создана", "ok")
            app.show_page("instances")
            target = app._pages.get("instances")
            if target is not None:
                target.refresh()

        app.run_job(f"Создание «{name}»", work, on_done=done)
