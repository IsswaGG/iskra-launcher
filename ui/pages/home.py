"""Страница «Играть»: выбранная сборка, кнопка запуска, журнал."""

from __future__ import annotations

import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from iskra import APP_VERSION
from iskra.util import human_size

from .. import theme, widgets


class HomePage(tk.Frame):
    page_title = "Играть"
    page_subtitle = ""

    def __init__(self, master, app) -> None:
        super().__init__(master, bg=theme.BG)
        self.app = app
        self.console = None
        self.progress_card = None
        self._instance_ids: list[str] = []
        self._build()

    # --- построение -----------------------------------------------------
    def _build(self) -> None:
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.pack(fill="both", expand=True)

        hero = widgets.Card(self.body, pad=22)
        hero.pack(fill="x")
        self.hero_card = hero

        left = tk.Frame(hero.body, bg=theme.SURFACE)
        left.pack(side="left", fill="both", expand=True)

        badges = tk.Frame(left, bg=theme.SURFACE)
        badges.pack(anchor="w")
        self.mc_badge = widgets.Badge(badges, "Minecraft", fg=theme.ACCENT,
                                      bg=theme.mix(theme.SURFACE, theme.ACCENT, 0.16))
        self.mc_badge.pack(side="left")
        self.loader_badge = widgets.Badge(badges, "Vanilla", fg=theme.BLUE,
                                          bg=theme.mix(theme.SURFACE, theme.BLUE, 0.16))
        self.loader_badge.pack(side="left", padx=(6, 0))

        self.name_label = tk.Label(left, text="Сборок пока нет", bg=theme.SURFACE, fg=theme.TEXT,
                                   font=theme.font(23, "bold"), anchor="w")
        self.name_label.pack(anchor="w", pady=(12, 2))
        self.meta_label = tk.Label(left, text="Создай первую сборку", bg=theme.SURFACE,
                                   fg=theme.MUTED, font=theme.font(10), anchor="w")
        self.meta_label.pack(anchor="w")
        self.account_label = tk.Label(left, text="", bg=theme.SURFACE, fg=theme.DIM,
                                      font=theme.font(9), anchor="w")
        self.account_label.pack(anchor="w", pady=(6, 0))
        self.playtime_label = tk.Label(left, text="", bg=theme.SURFACE, fg=theme.DIM,
                                       font=theme.font(9), anchor="w")
        self.playtime_label.pack(anchor="w")

        self.quick_button = widgets.Button(left, "Играть в установленную версию",
                                           self._quick_play, kind="primary",
                                           height=38, font_size=10, width=300)

        row = tk.Frame(left, bg=theme.SURFACE)
        row.pack(anchor="w", pady=(14, 0))
        tk.Label(row, text="Аккаунт", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(9), width=8, anchor="w").pack(side="left")
        self.account_var = tk.StringVar()
        self.account_select = widgets.Select(row, textvariable=self.account_var,
                                             width=26, height=34,
                                             on_change=lambda _e=None: self._on_account_change())
        self.account_select.pack(side="left")

        row2 = tk.Frame(left, bg=theme.SURFACE)
        row2.pack(anchor="w", pady=(8, 0))
        tk.Label(row2, text="Сборка", bg=theme.SURFACE, fg=theme.DIM,
                 font=theme.font(9), width=8, anchor="w").pack(side="left")
        self.instance_var = tk.StringVar()
        self.build_button = widgets.Select(
            row2, textvariable=self.instance_var, width=40, height=34,
            on_change=lambda _e=None: self._on_select(),
            search=True, format_menu=True)
        self.build_button.pack(side="left")
        self.instance_combo = None

        right = tk.Frame(hero.body, bg=theme.SURFACE)
        right.pack(side="right", padx=(20, 0))
        self.play_button = widgets.Button(right, "ИГРАТЬ", self._play, kind="primary",
                                          width=196, height=58, font_size=15)
        self.play_button.pack(pady=(4, 10))
        actions = tk.Frame(right, bg=theme.SURFACE)
        actions.pack()
        widgets.Button(actions, "Моды", self._open_mods, kind="ghost", height=30,
                       font_size=9, padx=12).pack(side="left", padx=3)
        widgets.Button(actions, "Папка", self._open_folder, kind="ghost", height=30,
                       font_size=9, padx=12).pack(side="left", padx=3)
        widgets.Button(actions, "Настройки", lambda: self.app.show_page("settings"),
                       kind="ghost", height=30, font_size=9, padx=12).pack(side="left", padx=3)

        self.progress_card = None
        self._build_clients()
        self._build_console()

    def _build_progress(self) -> None:
        self.progress_card = tk.Frame(self.body, bg=theme.BG)
        self.progress_bar = widgets.ProgressBar(self.progress_card, height=6, bg=theme.BG)
        self.progress_bar.pack(fill="x", pady=(12, 4))
        row = tk.Frame(self.progress_card, bg=theme.BG)
        row.pack(fill="x")
        self.progress_stage = tk.Label(row, text="", bg=theme.BG, fg=theme.MUTED,
                                       font=theme.font(9), anchor="w")
        self.progress_stage.pack(side="left")
        self.progress_stats = tk.Label(row, text="", bg=theme.BG, fg=theme.DIM,
                                       font=theme.font(9), anchor="e")
        self.progress_stats.pack(side="right")

    def _build_clients(self) -> None:
        self.clients_card = widgets.Card(self.body, pad=12)
        head = tk.Frame(self.clients_card.body, bg=theme.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text="Клиенты", bg=theme.SURFACE, fg=theme.TEXT,
                 font=theme.font(10, "bold")).pack(side="left")
        self.clients_hint = tk.Label(head, text="окно игры подписано ником",
                                     bg=theme.SURFACE, fg=theme.DIM, font=theme.font(8))
        self.clients_hint.pack(side="right")
        self.clients_body = tk.Frame(self.clients_card.body, bg=theme.SURFACE)
        self.clients_body.pack(fill="x", pady=(6, 0))

    def _build_console(self) -> None:
        card = widgets.Card(self.body, pad=0)
        self.log_card = card
        card.pack(fill="both", expand=True, pady=(14, 0))
        head = tk.Frame(card.body, bg=theme.SURFACE)
        head.pack(fill="x", padx=14, pady=(10, 6))
        self._journal_open = True
        self.journal_title = tk.Label(head, text="Журнал", bg=theme.SURFACE, fg=theme.TEXT,
                                      font=theme.font(10, "bold"), cursor="hand2")
        self.journal_title.pack(side="left")
        self.journal_chevron = tk.Label(head, text="▾", bg=theme.SURFACE, fg=theme.MUTED,
                                        font=theme.font(9), cursor="hand2")
        self.journal_chevron.pack(side="left", padx=(6, 0))
        for widget in (self.journal_title, self.journal_chevron):
            widget.bind("<Button-1>", lambda _e=None: self._toggle_journal())


        self.journal_preview = tk.Label(card.body, text="", bg=theme.SURFACE, fg=theme.DIM,
                                        font=theme.font(8), anchor="w")
        self.journal_preview.pack(fill="x", padx=16, pady=(0, 8))
        self.journal_preview.pack_forget()
        self.copy_button = widgets.Button(head, "Копировать", self._copy_menu,
                                          kind="subtle", height=24, font_size=8, padx=10)
        self.copy_button.pack(side="right", padx=3)
        widgets.Button(head, "Открыть лог", self._open_log, kind="subtle", height=24,
                       font_size=8, padx=10).pack(side="right", padx=3)
        widgets.Button(head, "Очистить", self._clear_log, kind="subtle", height=24,
                       font_size=8, padx=10).pack(side="right", padx=3)

        body = tk.Frame(card.body, bg=theme.SURFACE)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.console_body = body
        console_bg = theme.mix(theme.BG, theme.TEXT, 0.04)
        self.console = tk.Text(body, bg=console_bg, fg=theme.TEXT, bd=0, highlightthickness=0,
                               font=theme.mono(9), wrap="word", state="disabled",
                               insertbackground=theme.TEXT, padx=10, pady=8)
        scroll = widgets.SlimScrollbar(body, command=self.console.yview, bg=theme.SURFACE)
        self.console.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.console.pack(side="left", fill="both", expand=True)
        for tag, color in (("info", theme.TEXT), ("dim", theme.DIM), ("warn", theme.YELLOW),
                           ("error", theme.RED), ("ok", theme.GREEN), ("game", theme.MUTED)):
            self.console.tag_configure(tag, foreground=color)
        self._set_journal(False)

    # --- журнал -----------------------------------------------------------
    def _toggle_journal(self) -> None:
        self._set_journal(not self._journal_open)

    def _set_journal(self, opened: bool) -> None:
        if opened == getattr(self, "_journal_open", True):
            if not opened:
                self._update_preview()
            return
        self._journal_open = opened
        self.journal_chevron.configure(text="▾" if opened else "▸")
        if opened:
            self.console_body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
            self.journal_preview.pack_forget()
            self.log_card.pack(fill="both", expand=True, pady=(14, 0))
        else:
            self.console_body.pack_forget()
            self._update_preview()
            self.journal_preview.pack(fill="x", padx=16, pady=(0, 10))
            self.log_card.pack(fill="x", expand=False, pady=(14, 0))

    def _update_preview(self) -> None:
        last = ""
        try:
            if self.console is not None:
                lines = self.console.get("1.0", "end-1c").strip().splitlines()
                last = lines[-1] if lines else ""
        except tk.TclError:
            last = ""
        text = last if last else "пусто"
        if len(text) > 120:
            text = text[:117] + "…"
        self.journal_preview.configure(text=text)

    def append_log(self, text: str, kind: str = "info") -> None:
        if self.console is None:
            return
        self.console.configure(state="normal")
        self.console.insert("end", text + "\n", kind)
        lines = int(self.console.index("end-1c").split(".")[0])
        if lines > 2500:
            self.console.delete("1.0", "500.0")
        self.console.see("end")
        self.console.configure(state="disabled")
        if kind == "error" and not getattr(self, "_journal_open", True):
            self._set_journal(True)
        elif not getattr(self, "_journal_open", True):
            self._update_preview()

    def _clear_log(self) -> None:
        if self.console is not None:
            self.console.configure(state="normal")
            self.console.delete("1.0", "end")
            self.console.configure(state="disabled")

    def _open_log(self) -> None:
        from iskra.util import open_in_explorer

        open_in_explorer(self.app.service.paths.logs_dir())

    def _journal_text(self) -> str:
        instance = self.app.current_instance
        account = self.app.service.accounts.current()
        body = self.console.get("1.0", "end-1c") if self.console is not None else ""
        head = [f"Искра {APP_VERSION}"]
        if instance is not None:
            head.append(f"Сборка: {instance.name} ({instance.version_id})")
        if account is not None:
            head.append(f"Аккаунт: {account['name']}")
        head.append(f"Дата: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        return "\n".join(head) + "\n" + "-" * 40 + "\n" + body + "\n"

    def _copy_menu(self) -> None:
        from .. import chrome

        items = [("Скопировать текст", self._copy_text), ("Сохранить файлом…", self._copy_file)]
        chrome.show_popup(self, self.winfo_pointerx(), self.winfo_pointery(), items)

    def _copy_text(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self._journal_text())
        self.app.log("Журнал скопирован в буфер обмена", "ok")

    def _copy_file(self) -> None:
        name = f"iskra-log-{time.strftime('%Y%m%d-%H%M%S')}.txt"
        path = filedialog.asksaveasfilename(parent=self, title="Сохранить журнал",
                                            defaultextension=".txt", initialfile=name,
                                            filetypes=[("Текст", "*.txt")])
        if not path:
            return
        try:
            Path(path).write_text(self._journal_text(), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Журнал", str(exc))
            return
        self.app.log(f"Журнал сохранён: {path}", "ok")

    # --- прогресс ----------------------------------------------------------
    def show_launch(self, text: str, fraction: float) -> None:
        if self.progress_card is None:
            return
        if not self.progress_card.winfo_ismapped():
            self.progress_card.pack(fill="x", after=self.hero_card)
        self.progress_bar.set_fraction(fraction)
        self.progress_stage.configure(text=text)
        self.progress_stats.configure(
            text=f"осталось {max(0, int(round((1 - fraction) * 100)))}%")

    def show_progress(self, stage: str, detail: str, fraction: float, done: int,
                      total: int, speed: float) -> None:
        if self.progress_card is None:
            return
        if not self.progress_card.winfo_ismapped():
            self.progress_card.pack(fill="x", after=self.hero_card)
        self.progress_bar.set_fraction(fraction)
        self.progress_stage.configure(text=f"{stage} · {detail}" if detail else stage)
        stats = f"{human_size(done)} / {human_size(total)}"
        if speed:
            stats += f"  ·  {human_size(speed)}/с"
        self.progress_stats.configure(text=stats)

    def hide_progress(self) -> None:
        if self.progress_card is not None and self.progress_card.winfo_ismapped():
            self.progress_card.pack_forget()
        if self.progress_card is not None:
            self.progress_bar.set_fraction(0)
            self.progress_stage.configure(text="")
            self.progress_stats.configure(text="")

    # --- данные -------------------------------------------------------------
    def on_show(self) -> None:
        self.refresh()

    def _rebuild_values(self, instances=None, installed=None) -> list[str]:
        from iskra.naming import MAX_NAME, fit, short_version, version_label

        instances = instances if instances is not None else self.app.service.visible_instances()
        installed = installed if installed is not None else self._installed_versions()
        order = str((self.app.service.settings.data.get("ui") or {}).get("build_order") or "builds")

        def label_for(item) -> str:
            name = fit(item.name, MAX_NAME)
            tail = version_label(item.version_id, item.mc_version, item.loader)
            if name == tail or name in tail.split():
                return tail
            return f"{name}  ·  {tail}"

        builds = [(label_for(item), ("build", item.id, label_for(item))) for item in instances]
        used = {item.version_id for item in instances if item.loader == "vanilla"}
        versions = []
        for vid in installed:
            if vid in used:
                continue
            label = f"{short_version(vid)}  ·  версия"
            versions.append((label, ("version", vid, label)))

        groups = [("Сборки", builds), ("Версии", versions)]
        if order == "versions":
            groups.reverse()

        values: list[str] = []
        entries: list[tuple[str, str, str]] = []
        for title, items in groups:
            if not items:
                continue
            values.append(f"__sep__{title}")
            for _label, entry in items:
                values.append(entry[2])
                entries.append(entry)
        self._entries = entries
        self._build_label_for = label_for
        self._picker_values = values
        if getattr(self, "build_button", None) is not None:
            self.build_button.configure(values=values)
        return values

    def refresh(self) -> None:
        instances = self.app.service.visible_instances()
        installed = self._installed_versions()
        current = self.app.current_instance

        values = self._rebuild_values(instances, installed)
        if current is not None:
            self.instance_var.set(self._build_label_for(current))
            if self.quick_button.winfo_manager():
                self.quick_button.pack_forget()
            self._apply_instance(current)
        else:
            self.instance_var.set("")
            self.name_label.configure(text="Сборок пока нет")
            self.meta_label.configure(text="Создай первую сборку или выбери версию в списке")
            self.mc_badge.set_text("—")
            self.loader_badge.set_text("—")
            self._sync_quick_button()

        accounts = self.app.service.accounts.all()
        self.account_select.configure(values=[item["name"] for item in accounts])
        chosen = (self.app.service.account_for(current) if current is not None
                  else self.app.service.accounts.current())
        self.account_var.set(chosen["name"] if chosen else "")

        chosen_uuid = chosen["uuid"] if chosen is not None else ""
        if current is None:
            self.play_button.set_text("ИГРАТЬ")
            self.play_button.set_kind("primary")
            self.play_button.set_enabled(False)
        elif chosen_uuid and self.app.is_running(current.id, chosen_uuid):
            self.play_button.set_text("ОСТАНОВИТЬ")
            self.play_button.set_kind("danger")
            self.play_button.set_enabled(True)
        elif chosen_uuid and self.app.is_launching(current.id, chosen_uuid):
            self.play_button.set_text("ЗАПУСК…")
            self.play_button.set_kind("ghost")
            self.play_button.set_enabled(False)
        else:
            self.play_button.set_text("ИГРАТЬ")
            self.play_button.set_kind("primary")
            self.play_button.set_enabled(True)

        if current is not None:
            from iskra.stats import human_duration

            played = self.app.live_seconds(current.id)
            launches = self.app.live_launches(current.id)
            if played >= 60:
                text = f"наиграно {human_duration(played)}"
                if launches:
                    text += f" · запусков {launches}"
            elif launches:
                text = f"наиграно меньше минуты · запусков {launches}"
            else:
                text = "ещё не запускалась"
            self.playtime_label.configure(text=text)
        else:
            self.playtime_label.configure(text="")

        names_running = self.app.running_accounts(current.id) if current is not None else []
        self.account_label.configure(
            text=("запущено: " + ", ".join(names_running)) if names_running else "игр не запущено")
        self._apply_journal_visibility()
        self.refresh_clients()

    def update_clock(self) -> None:
        current = self.app.current_instance
        if current is None:
            return
        from iskra.stats import human_duration

        played = self.app.live_seconds(current.id)
        launches = self.app.live_launches(current.id)
        if played >= 60:
            text = f"наиграно {human_duration(played)}"
            if launches:
                text += f" · запусков {launches}"
        elif launches:
            text = f"наиграно меньше минуты · запусков {launches}"
        else:
            text = "ещё не запускалась"
        self.playtime_label.configure(text=text)

    def _apply_journal_visibility(self) -> None:
        ui = self.app.service.settings.data.get("ui") or {}
        show = bool(ui.get("show_journal", True))
        packed = bool(self.log_card.winfo_manager())
        if show and not packed:
            self.log_card.pack(fill="both", expand=True, pady=(14, 0))
        elif not show and packed:
            self.log_card.pack_forget()

    def refresh_clients(self) -> None:
        items = self.app.running_sessions()
        for child in self.clients_body.winfo_children():
            child.destroy()
        if not items:
            if self.clients_card.winfo_manager():
                self.clients_card.pack_forget()
            return
        if not self.clients_card.winfo_manager():
            if self.log_card.winfo_manager():
                self.clients_card.pack(fill="x", pady=(14, 0), before=self.log_card)
            else:
                self.clients_card.pack(fill="x", pady=(14, 0))
        for item in items:
            row = tk.Frame(self.clients_body, bg=theme.SURFACE)
            row.pack(fill="x", pady=2)
            session = item["session"]
            pid = session.process.pid if session.process is not None else "—"
            name = item["instance"].name if item["instance"] is not None else "?"
            nick = item["account"]["name"] if item["account"] is not None else "?"
            tk.Label(row, text="●", bg=theme.SURFACE, fg=theme.GREEN,
                     font=theme.font(9)).pack(side="left")
            tk.Label(row, text=f"{name} · {nick}", bg=theme.SURFACE, fg=theme.TEXT,
                     font=theme.font(9, "bold"), anchor="w").pack(side="left", padx=(8, 0))
            tk.Label(row, text=f"pid {pid}", bg=theme.SURFACE, fg=theme.DIM,
                     font=theme.mono(8)).pack(side="left", padx=(10, 0))
            widgets.Button(row, "Стоп", lambda k=item["key"]: self.app.stop_client(k),
                           kind="danger", height=24, font_size=8, padx=10).pack(side="right")
            widgets.Button(row, "Показать окно", lambda k=item["key"]: self.app.focus_client(k),
                           kind="ghost", height=24, font_size=8, padx=10).pack(side="right", padx=6)

    def _apply_instance(self, instance) -> None:
        from iskra.naming import short_version, version_badge

        self.name_label.configure(text=instance.name)
        loader_title = {"vanilla": "Vanilla", "fabric": "Fabric", "quilt": "Quilt",
                        "forge": "Forge", "neoforge": "NeoForge"}.get(instance.loader, instance.loader)
        self.mc_badge.set_text(version_badge(instance.version_id, instance.mc_version))
        self.loader_badge.set_text(loader_title)
        installed = self.app.service.meta.is_installed(instance.version_id)
        state = "установлена" if installed else "не установлена"
        self.meta_label.configure(text=f"{short_version(instance.mc_version)} · {state}")

    def _on_select(self, _event=None) -> None:
        label = self.instance_var.get()
        entry = next((item for item in getattr(self, "_entries", [])
                      if item[2] == label), None)
        if entry is None:
            return
        kind, ident, _label = entry
        if kind == "build":
            self.app.select_instance(ident)
            return
        try:
            instance = self.app.service.instance_for_version(ident)
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"Не удалось открыть версию {ident}: {exc}", "error")
            return
        self.app.select_instance(instance.id)
        self.refresh()

    def _on_account_change(self, _event=None) -> None:
        instance = self.app.current_instance
        if instance is None:
            return
        name = self.account_var.get()
        for item in self.app.service.accounts.all():
            if item["name"] == name:
                instance.data["account_uuid"] = item["uuid"]
                instance.save()
                self.app.refresh_ui()
                return

    # --- действия ------------------------------------------------------------
    def _installed_versions(self) -> list[str]:
        try:
            versions = list(self.app.service.installed_versions())
        except Exception:  # noqa: BLE001
            return []
        import re

        pattern = re.compile(r"(?:^|-)(?:fabric-loader|quilt-loader|neoforge|forge)-")
        versions = [item for item in versions if not pattern.search(str(item))]
        return sorted(versions, key=lambda item: self._version_key(item), reverse=True)

    @staticmethod
    def _version_key(text: str) -> tuple:
        parts = []
        for chunk in str(text).replace("-", ".").split("."):
            digits = "".join(ch for ch in chunk if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        return tuple(parts)

    def _sync_quick_button(self) -> None:
        versions = self._installed_versions()
        if not versions:
            if self.quick_button.winfo_manager():
                self.quick_button.pack_forget()
            return
        newest = versions[0]
        from iskra.naming import short_version

        self.quick_button.set_text(f"Играть в {short_version(newest)}")
        if not self.quick_button.winfo_manager():
            self.quick_button.pack(anchor="w", pady=(10, 0))

    def _quick_play(self) -> None:
        versions = self._installed_versions()
        if not versions:
            return
        vid = versions[0]
        try:
            instance = self.app.service.instance_for_version(vid)
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"Не удалось запустить {vid}: {exc}", "error")
            return
        self.app.select_instance(instance.id)
        self.refresh()
        self.app.launch_instance(instance)

    def _play(self) -> None:
        instance = self.app.current_instance
        if instance is None:
            self.app.show_page("instances")
            return
        chosen_name = self.account_var.get().strip()
        account = self.app.service.account_by_name(chosen_name) if chosen_name else None
        if account is None:
            account = self.app.service.account_for(instance)
        if account is not None:
            instance.data["account_uuid"] = account["uuid"]
            instance.save()
        if account is not None and self.app.is_running(instance.id, account["uuid"]):
            self.app.stop_all()
            return
        self.app.launch_instance(instance, account)

    def _open_mods(self) -> None:
        from .dialogs import open_mods_dialog

        instance = self.app.current_instance
        if instance is not None:
            open_mods_dialog(self.app, instance)

    def _open_folder(self) -> None:
        from iskra.util import open_in_explorer

        instance = self.app.current_instance
        if instance is not None:
            open_in_explorer(instance.game_dir)
