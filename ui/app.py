"""Главное окно лаунчера: сайдбар, страницы, фоновые задачи, журнал."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from collections import deque
from tkinter import messagebox, ttk

from iskra import APP_NAME, APP_VERSION
from iskra.service import LauncherService
from iskra.stats import Stats, human_duration
from iskra.util import Cancelled, CancelToken, Progress, human_size, is_ascii_path

from . import chrome, theme, widgets


class NavItem(tk.Canvas):
    def __init__(self, master, icon: str, title: str, command) -> None:
        super().__init__(master, height=44, bg=theme.SIDEBAR, highlightthickness=0, bd=0,
                         cursor="hand2")
        self._kind = icon
        self._title = title
        self._command = command
        self._active = False
        self._hover = False
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<Button-1>", lambda _e: self._command())

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        width = self.winfo_width()
        height = self.winfo_height()
        self.delete("all")
        background = theme.SURFACE if (self._active or self._hover) else theme.SIDEBAR
        self.configure(bg=background)
        if self._active:
            self.create_rectangle(0, 0, 3, height, fill=theme.ACCENT, outline="")
        color = theme.TEXT if (self._active or self._hover) else theme.MUTED
        self.create_text(26, height / 2, anchor="w", text=self._title,
                         fill=color, font=theme.font(11, "bold"))

    def _enter(self, _event=None) -> None:
        self._hover = True
        self._draw()

    def _leave(self, _event=None) -> None:
        self._hover = False
        self._draw()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._draw()


class App(tk.Tk):
    def __init__(self, service: LauncherService) -> None:
        super().__init__()
        self.service = service
        self.stats = Stats(service.paths)
        try:
            self.stats.close_stale_sessions()
        except Exception:  # noqa: BLE001
            pass
        self._session_started: dict[str, float] = {}
        try:
            service.normalize_instance_paths()
        except Exception:  # noqa: BLE001
            pass
        self._queue: queue.Queue = queue.Queue()
        self._jobs = 0
        self._token = CancelToken()
        self._sessions: dict[str, object] = {}
        self._launching: set[str] = set()
        self._line_buffers: dict[str, list[str]] = {}
        self._launch_stages: dict[str, tuple[str, float]] = {}
        self._finishing: set[str] = set()
        self._stage_done: set[str] = set()
        self._pages: dict = {}
        self._nav: dict = {}
        self._current_page: str | None = None
        self._lines: deque = deque(maxlen=5000)
        self._closing = False

        self._presence_obj = None
        self._update_busy = False
        self._tray = None
        self._tray_exit_requested = False
        self.title(APP_NAME)
        theme.apply_config(service.settings.data.get("appearance"))
        theme.setup(self)
        from iskra import icon, seasons

        icon.set_window_icon(self, icon.SPARK_COLOR, season=seasons.resolve(service.settings))
        icon.set_dark_titlebar(self, theme.SCHEME != "light", theme.BG)
        try:
            threading.Thread(target=seasons.sync_shortcuts, args=(service.settings,),
                             daemon=True).start()
        except Exception:  # noqa: BLE001
            pass
        width = int(service.settings.get("window.w", 1180) or 1180)
        height = int(service.settings.get("window.h", 740) or 740)
        self.geometry(f"{width}x{height}")
        self.minsize(1000, 640)
        self._set_icon()
        self._build()
        self.after(40, self._drain)
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_page("home")
        self.refresh_ui()
        self.after(700, self._presence_tick)
        if self.service.settings.get("updates.auto", True):
            self.after(2500, lambda: self.check_updates(False))
        self._window_visible = True
        self.bind("<Map>", lambda _e=None: setattr(self, "_window_visible", True))
        self.bind("<Unmap>", lambda _e=None: setattr(self, "_window_visible", False))
        self.bind("<Control-Shift-B>", lambda _e=None: self._owner_hotkey())
        self.bind("<Configure>", self._on_window_move, add="+")
        self._last_pos = (self.winfo_rootx(), self.winfo_rooty())
        self.bind("<Destroy>", lambda _e=None: self._drop_tray())
        self.after(120, self._cleanup_old_exe)
        self.after(150, self._report_data_dir)
        self.after(200, self._tidy_instances)
        # иконку создаём не на старте: она берёт время, а нужна только при сворачивании
        self.after(2500, self._setup_tray)
        self.after(300, self._apply_snow)
        self.after(900, self._prewarm_java)
        self.log(f"Папка данных: {service.paths.data}", "dim")
        if not is_ascii_path(service.paths.data):
            self.log(
                "Внимание: в пути к папке данных есть кириллица. "
                "Fabric и Quilt с таким путём не запустятся — смени папку в Настройках.",
                "warn",
            )

    # --- Discord Rich Presence -------------------------------------------
    def _presence(self):
        settings = self.service.settings
        enabled = bool(settings.get("integrations.discord", True))
        client_id = str(settings.get("integrations.discord_client_id", "") or "").strip()
        from iskra import discord

        if not enabled or not client_id:
            if self._presence_obj is not None:
                self._presence_obj.clear()
                self._presence_obj.close()
                self._presence_obj = None
            return None
        if self._presence_obj is None or self._presence_obj.client_id != client_id:
            if self._presence_obj is not None:
                self._presence_obj.close()
            self._presence_obj = discord.RichPresence(client_id)
        return self._presence_obj

    # --- автообновление ----------------------------------------------------
    def can_self_update(self) -> bool:
        from iskra import update

        return update.can_apply()

    def check_updates(self, manual: bool = False) -> None:
        from iskra import update

        settings = self.service.settings
        url = str(settings.get("updates.url", "") or "").strip()
        if not url:
            if manual:
                messagebox.showinfo(APP_NAME, "Не задана ссылка на манифест обновлений:\n"
                                              "Настройки → Обновления")
            return
        if getattr(self, "_update_busy", False):
            return
        self._update_busy = True
        if manual:
            self.log("Проверяю обновления…", "dim")

        def work():
            try:
                release = update.check(self.service.net, url)
            except Exception as exc:  # noqa: BLE001
                self.post(self._update_failed, str(exc), manual)
                return
            self.post(self._update_found, release, manual)

        threading.Thread(target=work, daemon=True, name="update-check").start()

    def _update_failed(self, error: str, manual: bool) -> None:
        self._update_busy = False
        if manual:
            messagebox.showerror(APP_NAME, f"Не удалось проверить обновления:\n{error}")

    def _update_found(self, release, manual: bool) -> None:
        self._update_busy = False
        if release is None:
            if manual:
                self.log("Обновлений нет — стоит последняя версия", "ok")
            return
        self.log(f"Доступно обновление {release.version}", "ok")
        try:
            from .updatedialog import UpdateDialog

            UpdateDialog(self, self, release)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Не удалось показать обновление: {exc}", "error")

    def start_update(self, dialog, release) -> None:
        from iskra import update

        def work():
            try:
                path = update.download(self.service.net, release)
            except Exception as exc:  # noqa: BLE001
                self.post(dialog.fail, f"Ошибка загрузки: {exc}")
                return
            self.post(dialog.set_progress, "Готово, перезапускаю лаунчер…")
            self.post(self._apply_update, path)

        threading.Thread(target=work, daemon=True, name="update-download").start()

    def update_from_file(self, source) -> None:
        """Обновление вручную: пользователь выбрал новый Iskra.exe."""
        from tkinter import filedialog

        from iskra import update

        path = filedialog.askopenfilename(parent=self, title="Выбери новый Iskra.exe",
                                          filetypes=[("Искра", "Iskra*.exe"), ("Все файлы", "*.*")])
        if not path:
            return
        try:
            prepared = update.install_from_file(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, str(exc))
            return
        self.log(f"Обновление из файла: {path}", "dim")
        self._apply_update(prepared)

    def _apply_update(self, path) -> None:
        from iskra import update

        if update.apply(path):
            self.log("Обновление скачано — лаунчер перезапустится", "ok")
            self.after(400, self._on_close)
        else:
            messagebox.showinfo(APP_NAME, f"Обновление скачано:\n{path}\n\n"
                                          f"Замени файл лаунчера вручную.")

    def _presence_tick(self) -> None:
        if self._closing:
            return
        try:
            self._update_presence()
        except Exception:  # noqa: BLE001
            pass
        self.after(8000, self._presence_tick)

    def _update_presence(self) -> None:
        presence = self._presence()
        if presence is None:
            return
        sessions = self.running_sessions()
        instance = self.current_instance
        if sessions:
            item = sessions[0]
            name = item["instance"].name if item["instance"] is not None else "Minecraft"
            nick = item["account"]["name"] if item["account"] is not None else ""
            version = item["instance"].mc_version if item["instance"] is not None else ""
            presence.update(f"Играет: {name}", f"{nick} · {version}".strip(" ·"),
                            "iskra", "Искра Лаунчер")
        else:
            name = instance.name if instance is not None else "Лаунчер"
            presence.update("В лаунчере", name, "iskra", "Искра Лаунчер")

    def _set_icon(self) -> None:
        try:
            import sys

            from iskra.paths import assets_dir

            assets = assets_dir()
            if sys.platform.startswith("win"):
                icon = assets / "iskra.ico"
                if icon.is_file():
                    self.iconbitmap(default=str(icon))
                return
            png = assets / "iskra.png"
            if png.is_file():
                import tkinter as tk

                photo = tk.PhotoImage(file=str(png))
                self.iconphoto(True, photo)
                self._iskra_icon = photo
        except Exception:  # noqa: BLE001
            pass

    # --- построение -----------------------------------------------------
    def _build(self) -> None:
        self.sidebar = tk.Frame(self, bg=theme.SIDEBAR, width=236)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=theme.SIDEBAR)
        brand.pack(fill="x", pady=(20, 16), padx=16)
        self.brand_mark = chrome.SparkMark(brand, size=64, bg=theme.SIDEBAR)
        self.brand_mark.pack()
        self.brand_label = tk.Label(brand, text="ИСКРА", fg=theme.ACCENT, bg=theme.SIDEBAR,
                                    font=theme.font(20, "bold"))
        self.brand_label.pack(pady=(6, 0))


        for key, icon, title in (("home", "home", "Играть"), ("versions", "versions", "Версии"),
                                 ("instances", "instances", "Сборки"), ("settings", "settings", "Настройки")):
            item = NavItem(self.sidebar, icon, title, lambda name=key: self.show_page(name))
            item.pack(fill="x", padx=12, pady=2)
            self._nav[key] = item

        self.account_box = tk.Frame(self.sidebar, bg=theme.SURFACE, cursor="hand2")
        self.account_box.pack(side="bottom", fill="x", padx=12, pady=(10, 8))
        inner = tk.Frame(self.account_box, bg=theme.SURFACE)
        inner.pack(fill="x", padx=14, pady=10)
        self.account_name = tk.Label(inner, text="нет аккаунта", bg=theme.SURFACE, fg=theme.TEXT,
                                     font=theme.font(10, "bold"), anchor="w")
        self.account_name.pack(fill="x")
        self.account_uuid = tk.Label(inner, text="нажми, чтобы добавить", bg=theme.SURFACE,
                                     fg=theme.DIM, font=theme.font(8), anchor="w")
        self.account_uuid.pack(fill="x")
        for widget in (self.account_box, inner, self.account_name, self.account_uuid):
            widget.bind("<Button-1>", lambda _event: self._open_accounts())

        self.content = tk.Frame(self, bg=theme.BG)
        self.content.pack(side="left", fill="both", expand=True)

        header = tk.Frame(self.content, bg=theme.BG)
        header.pack(fill="x", padx=26, pady=(20, 8))
        self.header_title = tk.Label(header, text="", bg=theme.BG, fg=theme.TEXT,
                                     font=theme.font(19, "bold"), anchor="w")
        self.header_title.pack(anchor="w")
        self.header_sub = tk.Label(header, text="", bg=theme.BG, fg=theme.DIM,
                                   font=theme.font(10), anchor="w")
        self.header_sub.pack(anchor="w", pady=(1, 0))
        self.header_right = tk.Frame(header, bg=theme.BG)
        self.header_right.pack(side="right", anchor="ne")

        self.status_frame = tk.Frame(self.content, bg=theme.SIDEBAR, height=38)
        self.status_frame.pack(side="bottom", fill="x")
        self.status_frame.pack_propagate(False)
        self.status_bar = widgets.ProgressBar(self.status_frame, height=3, bg=theme.SIDEBAR)
        self.status_bar.pack(side="top", fill="x")
        self.status_label = tk.Label(self.status_frame, text="Готово", bg=theme.SIDEBAR,
                                     fg=theme.MUTED, font=theme.font(9), anchor="w")
        self.status_label.pack(side="left", padx=14)
        self.status_pct = tk.Label(self.status_frame, text="", bg=theme.SIDEBAR,
                                   fg=theme.DIM, font=theme.font(9))
        self.status_pct.pack(side="right", padx=14)
        self.cancel_button = widgets.Button(self.status_frame, "Отмена", self._cancel_job,
                                            kind="subtle", height=22, font_size=8, padx=10)
        self.cancel_button.pack(side="right", padx=6, pady=7)
        self.cancel_button.set_enabled(False)

        self.page_host = tk.Frame(self.content, bg=theme.BG)
        self.page_host.pack(fill="both", expand=True, padx=20, pady=(0, 10))

    # --- страницы ---------------------------------------------------------
    def _create_page(self, key: str):
        if key == "home":
            from .pages.home import HomePage
            return HomePage(self.page_host, self)
        if key == "versions":
            from .pages.versions import VersionsPage
            return VersionsPage(self.page_host, self)
        if key == "instances":
            from .pages.instances import InstancesPage
            return InstancesPage(self.page_host, self)
        from .pages.settings import SettingsPage
        return SettingsPage(self.page_host, self)

    def show_page(self, key: str) -> None:
        try:
            widgets.close_popups()
        except Exception:  # noqa: BLE001
            pass
        if key == self._current_page:
            return
        page = self._pages.get(key)
        if page is None:
            page = self._create_page(key)
            self._pages[key] = page
        previous = self._pages.get(self._current_page) if self._current_page else None
        if previous is not None and previous is not page:
            previous.pack_forget()
        page.pack(fill="both", expand=True)
        self._current_page = key
        snow = getattr(self, "_snow", None)
        if snow is not None:
            try:
                snow.lift()
            except Exception:  # noqa: BLE001
                pass
        for name, item in self._nav.items():
            item.set_active(name == key)
        self.set_header(getattr(page, "page_title", ""), getattr(page, "page_subtitle", ""))
        try:
            page.on_show()
        except Exception as exc:  # noqa: BLE001
            self.log(f"Ошибка страницы: {exc}", "error")

    def reload_theme(self) -> None:
        """Пересобирает интерфейс с новой палитрой."""
        theme.apply_config(self.service.settings.data.get("appearance"))
        theme.setup(self)
        widgets.clear_images()
        from iskra import icon, seasons

        icon.set_window_icon(self, icon.SPARK_COLOR,
                             season=seasons.resolve(self.service.settings))
        icon.set_dark_titlebar(self, theme.SCHEME != "light", theme.BG)
        current = self._current_page or "home"
        self._destroy_snow()
        for child in self.winfo_children():
            child.destroy()
        self._pages.clear()
        self._nav.clear()
        self._current_page = None
        self.configure(bg=theme.BG)
        self._build()
        self.show_page(current)
        self.refresh_ui()
        self.after(60, self._apply_snow)

    def set_header(self, title: str, subtitle: str = "", right_widget=None) -> None:
        self.header_title.configure(text=title)
        self.header_sub.configure(text=subtitle)
        for child in self.header_right.winfo_children():
            child.destroy()
        if right_widget is not None:
            right_widget.pack(in_=self.header_right)

    # --- журнал ------------------------------------------------------------
    def log(self, text: str, kind: str = "info") -> None:
        self._lines.append((kind, text))
        page = self._pages.get("home")
        if page is not None and getattr(page, "console", None) is not None:
            try:
                page.append_log(text, kind)
            except tk.TclError:
                pass

    # --- статус и прогресс -------------------------------------------------
    def status(self, text: str, fraction: float | None = None) -> None:
        self.status_label.configure(text=text)
        if fraction is None:
            self.status_bar.set_fraction(0)
        else:
            self.status_bar.set_fraction(fraction)

    def _on_progress(self, stage: str, detail: str, done: int, total: int, elapsed: float) -> None:
        self.post(self._apply_progress, stage, detail, done, total, elapsed)

    def _apply_progress(self, stage, detail, done, total, elapsed) -> None:
        fraction = (done / total) if total else 0.0
        self.status(f"{stage} {detail}".strip(), fraction)
        speed = (done / elapsed) if elapsed > 0.5 else 0
        self.status_pct.configure(text=f"{human_size(done)} / {human_size(total)}"
                                       + (f"  ·  {human_size(speed)}/с" if speed else ""))
        page = self._pages.get("home")
        if page is not None and getattr(page, "progress_card", None) is not None:
            page.show_progress(stage, detail, fraction, done, total, speed)

    # --- очередь событий ---------------------------------------------------
    def post(self, fn, *args) -> None:
        self._queue.put((fn, args))

    def _drain(self) -> None:
        try:
            while True:
                fn, args = self._queue.get_nowait()
                try:
                    fn(*args)
                except Exception as exc:  # noqa: BLE001
                    print(f"[ui] {exc}")
        except queue.Empty:
            pass
        if not self._closing:
            self.after(40, self._drain)

    # --- фоновые задачи -----------------------------------------------------
    def run_job(self, title: str, func, on_done=None, on_error=None) -> None:
        if self._jobs:
            return
        self._jobs += 1
        self._token = CancelToken()
        self._token_cb = self._token
        progress = Progress(callback=self._on_progress)
        self.cancel_button.set_enabled(True)
        self.status(title)
        self.status_pct.configure(text="")
        self.log(title, "info")

        def work():
            try:
                result = func(progress, self._token)
                self.post(self._finish_job, on_done, result, None)
            except Cancelled:
                self.post(self._finish_job, on_error, None, Cancelled("Отменено"))
            except Exception as exc:  # noqa: BLE001
                self.post(self._finish_job, on_error, None, exc)

        threading.Thread(target=work, daemon=True, name="iskra-job").start()

    def _finish_job(self, callback, result, error) -> None:
        self._jobs = max(0, self._jobs - 1)
        self.cancel_button.set_enabled(False)
        page = self._pages.get("home")
        if page is not None and getattr(page, "progress_card", None) is not None:
            page.hide_progress()
        if error is None:
            self.status("Готово")
            self.status_pct.configure(text="")
        elif isinstance(error, Cancelled):
            self.status("Отменено")
            self.log("Операция отменена", "warn")
        else:
            self.status("Ошибка")
            self.log(str(error), "error")
        if callback is not None:
            try:
                callback(result if error is None else error)
            except Exception as exc:  # noqa: BLE001
                self.log(f"Ошибка обработчика: {exc}", "error")

    def _cancel_job(self) -> None:
        if self._jobs:
            self._token.cancel()
            self.log("Отмена…", "warn")

    # --- сборки -------------------------------------------------------------
    @property
    def current_instance(self):
        from iskra.instances import Instance
        iid = str(self.service.settings.data.get("last_instance") or "")
        instance = self.service.instances.get(iid) if iid else None
        if instance is None:
            items = self.service.instances.list()
            instance = items[0] if items else None
        return instance

    def select_instance(self, iid: str) -> None:
        self.service.settings.data["last_instance"] = iid
        self.service.settings.save()
        self.refresh_ui()

    def refresh_ui(self) -> None:
        account = self.service.accounts.current()
        if account:
            self.account_name.configure(text=account["name"])
            self.account_uuid.configure(text="локальный аккаунт")
        else:
            self.account_name.configure(text="нет аккаунта")
            self.account_uuid.configure(text="нажми, чтобы добавить")
        page = self._pages.get(self._current_page or "")
        if page is not None and hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as exc:  # noqa: BLE001
                self.log(f"Ошибка обновления: {exc}", "error")

    def _open_accounts(self) -> None:
        from .pages.accounts_dialog import AccountsDialog

        AccountsDialog(self)

    # --- запуск игры ---------------------------------------------------------
    @staticmethod
    def _session_key(instance_id: str, account_uuid: str) -> str:
        return f"{instance_id}|{account_uuid}"

    def _instance_sessions(self, instance_id: str) -> list:
        prefix = f"{instance_id}|"
        return [session for key, session in self._sessions.items() if key.startswith(prefix)]

    def running_count_for(self, instance_id: str) -> int:
        return sum(1 for session in self._instance_sessions(instance_id) if session.running)

    def running_accounts(self, instance_id: str) -> list[str]:
        names = []
        for key, session in self._sessions.items():
            if not key.startswith(f"{instance_id}|") or not session.running:
                continue
            uuid = key.split("|", 1)[1]
            account = self.service.accounts.get(uuid)
            names.append(account["name"] if account else uuid[:8])
        return names

    def launch_stage_for(self, instance_id: str):
        best = None
        for key, stage in self._launch_stages.items():
            if key.startswith(f"{instance_id}|") and (best is None or stage[1] < best[1]):
                best = stage
        return best

    def _set_stage(self, key: str, text: str, value: float) -> None:
        self.post(self._apply_stage, key, text, float(value))

    def _apply_stage(self, key: str, text: str, value: float) -> None:
        previous = self._launch_stages.get(key)
        if previous is not None and previous[1] > value:
            text, value = previous
        self._launch_stages[key] = (text, value)
        self.status(f"{text} · {int(value * 100)}%", value)
        instance_id = key.split("|", 1)[0]
        current = self.current_instance
        page = self._pages.get("home")
        if page is not None and current is not None and current.id == instance_id:
            page.show_launch(text, value)
        if value >= 0.95 and key not in self._finishing:
            self._finishing.add(key)
            self.after(2500, lambda: self._finish_stage(key))
        if value >= 1.0:
            self.after(1500, lambda: self._clear_stage(key))

    def _finish_stage(self, key: str) -> None:
        self._finishing.discard(key)
        self._stage_done.add(key)
        if key in self._launch_stages:
            self._set_stage(key, "Игра запущена", 1.0)

    def _clear_stage(self, key: str) -> None:
        self._launch_stages.pop(key, None)
        self._finishing.discard(key)
        page = self._pages.get("home")
        if page is not None and not self._launch_stages:
            page.hide_progress()

    @staticmethod
    def _stage_from_line(line: str):
        low = line.lower()
        if "backend library" in low or ("lwjgl" in low and "version" in low):
            return "Инициализация графики", 0.72
        if "setting user" in low:
            return "Вход в игру", 0.86
        if "sound engine started" in low or "openal initialized" in low:
            return "Загрузка меню", 0.95
        if "created: " in low and "textures" in low:
            return "Почти готово", 0.99
        return None

    def running_sessions(self) -> list[dict]:
        items = []
        for key, session in self._sessions.items():
            if not session.running:
                continue
            instance_id, _, uuid = key.partition("|")
            items.append({
                "key": key,
                "instance": self.service.instances.get(instance_id),
                "account": self.service.accounts.get(uuid),
                "session": session,
            })
        return items

    def stop_client(self, key: str) -> None:
        session = self._sessions.get(key)
        if session is not None and session.running:
            setattr(session, "stopped_by_user", True)
            session.stop()

    def focus_client(self, key: str) -> None:
        session = self._sessions.get(key)
        if session is None or session.process is None:
            return
        from iskra import windowing
        windowing.focus_process(session.process.pid)

    def _retitle_loop(self, account: dict, session) -> None:
        """Дописывает ник к заголовку окна игры, чтобы клиенты различались."""
        from iskra import windowing
        nick = account["name"]
        for _ in range(40):
            if not session.running or session.process is None:
                return
            windowing.retitle_process(session.process.pid, nick)
            time.sleep(1.5)

    def is_running(self, instance_id: str, account_uuid: str = "") -> bool:
        if account_uuid:
            session = self._sessions.get(self._session_key(instance_id, account_uuid))
            return session is not None and session.running
        return self.running_count_for(instance_id) > 0

    def is_launching(self, instance_id: str, account_uuid: str = "") -> bool:
        if account_uuid:
            return self._session_key(instance_id, account_uuid) in self._launching
        return any(key.startswith(f"{instance_id}|") for key in self._launching)

    @property
    def running_count(self) -> int:
        return sum(1 for session in self._sessions.values() if session.running)

    def launch_instance(self, instance, account: dict | None = None) -> None:
        if instance is None:
            messagebox.showinfo(APP_NAME, "Сначала создай сборку на вкладке «Сборки»")
            self.show_page("instances")
            return
        account = account or self.service.account_for(instance)
        if account is None:
            messagebox.showinfo(APP_NAME, "Добавь локальный аккаунт: Играть → Аккаунты")
            self.show_page("settings")
            return
        key = self._session_key(instance.id, account["uuid"])
        if self.is_running(instance.id, account["uuid"]):
            self.stop_game(instance, account)
            return
        if key in self._launching:
            return

        self._launching.add(key)
        self._set_stage(key, "Подготовка", 0.08)
        self.log(f"Запуск «{instance.name}» ({account['name']})…", "info")
        self.refresh_ui()

        def work():
            try:
                session = self.service.launch(
                    instance, account=account,
                    on_line=lambda line: self._game_line(key, line))
                self.post(self._game_started, instance, account, session)
            except Exception as exc:  # noqa: BLE001
                self.post(self._game_failed, instance, account, exc)
            finally:
                self._launching.discard(key)

        threading.Thread(target=work, daemon=True, name=f"launch-{key}").start()

    def _game_failed(self, instance, account, error) -> None:
        self.log(f"Не удалось запустить «{instance.name}» ({account['name']}): {error}", "error")
        self.refresh_ui()
        messagebox.showerror(APP_NAME, str(error))

    def _game_started(self, instance, account, session) -> None:
        key = self._session_key(instance.id, account["uuid"])
        self._sessions[key] = session
        self._session_started[key] = time.monotonic()
        try:
            self.stats.start_session(key, instance.id, instance.name, account["name"])
        except Exception:  # noqa: BLE001
            pass
        self._line_buffers.setdefault(key, [])
        self._set_stage(key, "Клиент запущен, ждём окно", 0.55)
        self.log(f"Игра запущена: {instance.name} / {account['name']} "
                 f"(pid {session.process.pid})", "ok")
        self.refresh_ui()
        self.after(200, lambda: self._flush_lines(key))
        self.after(900, lambda: self._watch_session(instance, account, session))
        self._start_clock_tick()
        threading.Thread(target=self._retitle_loop, args=(account, session),
                         daemon=True).start()

    def live_seconds(self, instance_id: str | None = None) -> float:
        return self.stats.live_seconds(instance_id)

    def live_launches(self, instance_id: str | None = None) -> int:
        return self.stats.live_launches(instance_id)


    def _start_clock_tick(self) -> None:
        if getattr(self, "_clock_after", None) is not None:
            return
        self._clock_after = self.after(1000, self._clock_tick)

    def _clock_tick(self) -> None:
        self._clock_after = None
        if self.running_count:
            for key, page in self._pages.items():
                updater = getattr(page, "update_clock", None)
                if callable(updater):
                    try:
                        updater()
                    except Exception:  # noqa: BLE001
                        pass
            self._clock_after = self.after(1000, self._clock_tick)

    def _game_line(self, key: str, line: str) -> None:
        self._line_buffers.setdefault(key, []).append(line)
        if key in self._stage_done:
            return
        stage = self._stage_from_line(line)
        if stage is not None:
            self._set_stage(key, stage[0], stage[1])

    def _flush_lines(self, key: str) -> None:
        buffer = self._line_buffers.get(key)
        if buffer:
            chunk = buffer[:]
            buffer.clear()
            prefix = ""
            if self.running_count > 1:
                instance_id, _, uuid = key.partition("|")
                instance = self.service.instances.get(instance_id)
                account = self.service.accounts.get(uuid)
                label = instance.name if instance is not None else instance_id
                if account is not None:
                    label += f"/{account['name']}"
                prefix = f"[{label}] "
            for line in chunk:
                self.log(prefix + line, "game")
        session = self._sessions.get(key)
        if session is not None and session.running:
            self.after(250, lambda: self._flush_lines(key))

    def _watch_session(self, instance, account, session) -> None:
        if session.running:
            self.after(900, lambda: self._watch_session(instance, account, session))
            return
        key = self._session_key(instance.id, account["uuid"])
        self._flush_lines(key)
        self._sessions.pop(key, None)
        self._launch_stages.pop(key, None)
        self._stage_done.discard(key)
        self._finishing.discard(key)
        self._session_started.pop(key, None)
        try:
            played = self.stats.finish_session(key)
        except Exception:  # noqa: BLE001
            played = 0.0
        if played >= 5:
            self.log(f"Наиграно за сеанс: {human_duration(played)} "
                     f"(всего по сборке: {human_duration(self.stats.instance_seconds(instance.id))})",
                     "dim")
        self.log(f"Игра «{instance.name}» / {account['name']} завершена "
                 f"(код {session.exit_code})", "dim")
        stopped_manually = bool(getattr(session, "stopped_by_user", False))
        if session.exit_code not in (0, None) and not stopped_manually:
            self.after(60, lambda i=instance, a=account, c=session.exit_code: self._maybe_show_crash(i, a, c))
        if not self.running_count:
            self._launch_stages.clear()
            self._finishing.clear()
            self._stage_done.clear()
            self.status("Готово")
            self.status_pct.configure(text="")
        self.refresh_ui()

    def _maybe_show_crash(self, instance, account, exit_code) -> None:
        """Разбор показываем только для настоящего краша."""
        from iskra import crash as crash_mod

        try:
            log_text, crash_text = crash_mod.collect_logs(instance)
            if crash_mod.normal_exit(log_text, crash_text):
                self.log("Игра закрылась штатно", "dim")
                return
        except Exception:  # noqa: BLE001
            pass
        self._show_crash(instance, account, exit_code)

    def _show_crash(self, instance, account, exit_code) -> None:
        """Разбирает лог и объясняет причину падения."""
        from iskra import crash as crash_mod

        from .crashdialog import CrashDialog

        try:
            log_text, crash_text = crash_mod.collect_logs(instance)
            diagnosis = crash_mod.analyze(exit_code, log_text, crash_text)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Не удалось разобрать краш: {exc}", "error")
            return
        self.log(f"Разбор краша: {diagnosis.title}", "warn")
        for step in diagnosis.steps:
            self.log(f"   · {step}", "dim")
        if not self.service.settings.get("ui.crash_dialog", True):
            return
        try:
            CrashDialog(self, self, instance, account, diagnosis, exit_code)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Окно разбора не открылось: {exc}", "error")

    def stop_all(self) -> None:
        """Гасит все запущенные клиенты (все сборки и аккаунты)."""
        running = [session for session in self._sessions.values() if session.running]
        if not running:
            return
        self.log(f"Останавливаю клиентов: {len(running)}", "warn")
        for session in running:
            try:
                setattr(session, "stopped_by_user", True)
                session.stop()
            except Exception:  # noqa: BLE001
                pass

    def stop_game(self, instance=None, account: dict | None = None) -> None:
        if instance is None:
            instance = self.current_instance
        if instance is None:
            return
        if account is not None:
            session = self._sessions.get(self._session_key(instance.id, account["uuid"]))
            if session is not None and session.running:
                self.log(f"Остановка «{instance.name}» ({account['name']})…", "warn")
                session.stop()
            return
        for key, session in list(self._sessions.items()):
            if key.startswith(f"{instance.id}|") and session.running:
                self.log(f"Остановка «{instance.name}»…", "warn")
                session.stop()

    # --- прочее ---------------------------------------------------------------
    def _on_wheel(self, event) -> None:
        widget = self.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if isinstance(widget, widgets.ScrollFrame):
                widget.scroll(event.delta)
                return
            widget = getattr(widget, "master", None)

    def _finish_running_sessions(self) -> None:
        """Сохраняет время активных клиентов при выходе из лаунчера."""
        now = time.time()
        for key, started in list(self._session_started.items()):
            instance_id, _, uuid = key.partition("|")
            instance = self.service.instances.get(instance_id)
            account = self.service.accounts.get(uuid)
            self.stats.add_session(instance_id,
                                   instance.name if instance is not None else instance_id,
                                   account["name"] if account is not None else "",
                                   now - started)
        self._session_started.clear()

    def _cleanup_old_exe(self) -> None:
        try:
            from iskra import update

            if update.cleanup_old():
                self.log("Старая версия лаунчера удалена после обновления", "dim")
        except Exception:  # noqa: BLE001
            pass

    def _report_data_dir(self) -> None:
        note = getattr(self.service.settings, "data_dir_note", None)
        if not note:
            return
        for line in note.splitlines():
            self.log(line, "warn")
        self.service.settings.data_dir_note = None
        try:
            self.service.settings.save()
        except Exception:  # noqa: BLE001
            pass

    def _tidy_instances(self) -> None:
        try:
            self.service.tidy_instances()
        except Exception:  # noqa: BLE001
            pass

    def _setup_tray(self) -> None:
        import sys

        if not sys.platform.startswith("win"):
            return
        from iskra import tray
        from iskra.paths import assets_dir

        try:
            # колбэки трея приходят из его потока — перебрасываем в основной
            self._tray = tray.TrayIcon(
                self, assets_dir() / "iskra.ico", APP_NAME,
                lambda: self.post(self._restore_from_tray),
                lambda: self.post(self._tray_exit),
                menu_items=lambda: [
                    ("Закрыть сессии", lambda: self.post(self.stop_all), self.running_count > 0),
                ])
        except Exception as exc:  # noqa: BLE001
            self._tray = None
            self.log(f"Иконка в трее недоступна: {exc}", "warn")

    def _move_child_windows(self, pos) -> None:
        """Диалоги и окна лаунчера едут вместе с главным окном."""
        offsets = self.__dict__.setdefault("_window_offsets", {})
        alive = set()
        for child in self.winfo_children():
            if child.winfo_class() != "Toplevel" or widgets.is_tracked(child):
                continue
            try:
                alive.add(str(child))
                if str(child) not in offsets:
                    offsets[str(child)] = (child.winfo_rootx() - pos[0],
                                           child.winfo_rooty() - pos[1])
                dx, dy = offsets[str(child)]
                child.geometry(f"+{pos[0] + dx}+{pos[1] + dy}")
            except tk.TclError:
                continue
        for key in list(offsets):
            if key not in alive:
                offsets.pop(key, None)

    def _on_window_move(self, event) -> None:
        """Меню и списки едут вместе с окном лаунчера."""
        if event.widget is not self:
            return
        pos = (self.winfo_rootx(), self.winfo_rooty())
        if pos != getattr(self, "_last_pos", pos):
            self._last_pos = pos
            widgets.reposition_popups()
            self._move_child_windows(pos)
            # добираем последний шаг перетаскивания
            self.after(60, widgets.reposition_popups)

    def _owner_hotkey(self) -> None:
        """Ctrl+Shift+B: включить/снять «требуется обновление» по коду владельца."""
        from tkinter import simpledialog

        from iskra import owner

        if not owner.is_owner_mode(self.service.settings):
            code = simpledialog.askstring("Код владельца", "Введи код владельца:",
                                          show="•", parent=self)
            if not code:
                return
            if not owner.is_owner(self.service.settings, code):
                self.log("Код владельца неверный", "error")
                messagebox.showerror(APP_NAME, "Неверный код владельца.")
                return
        enabled = not owner.block_enabled(self.service.settings)
        if enabled:
            if not messagebox.askyesno(APP_NAME,
                                       "Включить режим «требуется обновление»?\n"
                                       "Лаунчер перестанет запускаться."):
                return
        try:
            owner.set_block(self.service.settings, enabled)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, str(exc))
            return
        self.log("Режим обновления включён" if enabled else "Режим обновления снят",
                 "warn" if enabled else "ok")
        messagebox.showinfo(APP_NAME,
                            "Включено: при следующем запуске лаунчер покажет экран обновления."
                            if enabled else "Блокировка снята.")

    def _prewarm_java(self) -> None:
        """Определяем Java заранее в фоне, чтобы настройки открывались мгновенно."""
        import threading

        def work() -> None:
            try:
                self.service.java.detect()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=work, daemon=True, name="java-prewarm").start()

    def _snow_enabled(self) -> bool:
        return bool(((self.service.settings.data.get("ui") or {}).get("snow", True)))

    def _destroy_snow(self) -> None:
        overlay = getattr(self, "_snow", None)
        if overlay is not None:
            try:
                overlay.destroy()
            except Exception:  # noqa: BLE001
                pass
        self._snow = None

    def _apply_snow(self) -> None:
        self._destroy_snow()
        if not self._snow_enabled():
            return
        try:
            from iskra import snow

            self._snow = snow.SnowOverlay(self)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Снег не запустился: {exc}", "dim")

    def _drop_tray(self) -> None:
        tray = getattr(self, "_tray", None)
        if tray is not None:
            try:
                tray.remove()
            except Exception:  # noqa: BLE001
                pass
            self._tray = None

    def _activation_state(self) -> str:
        """Ответ второму запуску: окно поднимаем всегда (и из трея, и из свёрнутого)."""
        hidden = (not getattr(self, "_window_visible", True)
                  or str(self.state()) in ("iconic", "withdrawn"))
        self.post(self._restore_from_tray)
        return "hidden" if hidden else "visible"

    def _tray_log(self, message: str) -> None:
        try:
            from iskra.tray import _log
            _log(f"[app] {message}")
        except Exception:  # noqa: BLE001
            pass

    def _restore_from_tray(self) -> None:
        self._tray_log(f"restore: visible={getattr(self, '_window_visible', None)} "
                       f"state={self.state()} сессий={len(self._sessions)}")
        try:
            from iskra import windowing

            # если игра развёрнута на весь экран, лаунчер иначе не увидеть
            for session in list(self._sessions.values()):
                if session.running and session.process is not None:
                    try:
                        windowing.minimize_process(session.process.pid)
                    except Exception:  # noqa: BLE001
                        pass

            self.deiconify()
            self.state("normal")
            self.update_idletasks()
            self.attributes("-topmost", True)
            self.lift()
            self.focus_force()
            try:
                windowing.bring_to_front(self.winfo_id())
            except Exception:  # noqa: BLE001
                pass
            self.after(600, self._drop_topmost)
            self._tray_log(f"restore готов: state={self.state()} "
                           f"видно={bool(self.winfo_viewable())}")
        except Exception as exc:  # noqa: BLE001
            self._tray_log(f"restore ошибка: {exc!r}")

    def _drop_topmost(self) -> None:
        try:
            self.attributes("-topmost", False)
            self.lift()
        except Exception:  # noqa: BLE001
            pass

    def _hide_to_tray(self) -> None:
        if self._tray is None:
            self._setup_tray()
        self._tray_log("hide: сворачиваю в трей")
        if self._tray is not None:
            self._tray.rehook()
        try:
            self.withdraw()
        except Exception:  # noqa: BLE001
            return
        running = self.running_count
        self.log("Лаунчер свёрнут в трей" + (f", клиентов запущено: {running}" if running else ""),
                 "dim")

    def _tray_exit(self) -> None:
        self._tray_exit_requested = True
        try:
            self.after(0, self._on_close)
        except Exception:  # noqa: BLE001
            pass

    def _on_close(self) -> None:
        """Закрытие окна: есть сессии — в трей; иначе по настройке (по умолчанию — выход)."""
        if self._closing:
            return
        if not self._tray_exit_requested:
            if self.running_count and self._tray is not None:
                # клиенты живы: лаунчер уходит в трей, чтобы их можно было остановить
                self._hide_to_tray()
                return
            if bool(self.service.settings.get("ui.tray", False)) and self._tray is not None:
                self._hide_to_tray()
                return
        self._quit()

    def _quit(self) -> None:
        if self.running_count:
            if not messagebox.askyesno(APP_NAME, "Игры ещё запущены. Остановить их и выйти?"):
                return
            for session in list(self._sessions.values()):
                try:
                    session.stop()
                except Exception:  # noqa: BLE001
                    pass
        try:
            self.service.settings.data["window"] = {"w": self.winfo_width(), "h": self.winfo_height()}
            self.service.settings.save()
        except Exception:  # noqa: BLE001
            pass
        self._closing = True
        try:
            from iskra import single
            single.stop_server()
        except Exception:  # noqa: BLE001
            pass
        if self._tray is not None:
            try:
                self._tray.remove()
            except Exception:  # noqa: BLE001
                pass
            self._tray = None
        self.destroy()


def _already_running() -> None:
    """Короткая плашка «уже запущен» — закрывается сама, процесс не висит."""
    try:
        from ui.notice import notice

        notice("Лаунчер уже запущен — окно открыто.", seconds=4.0)
    except Exception:  # noqa: BLE001
        pass


def run(service: LauncherService) -> int:
    from iskra import single

    if not single.acquire():
        # уже запущен: если он в трее — просто показываем окно, иначе сообщаем
        state = single.notify_existing()
        if state is None:
            single.focus_existing()
            _already_running()
        elif state == "visible":
            _already_running()
        return 0
    # блокировка владельцем: лаунчер не запускается вообще
    blocked = service.settings.data.get("blocked") or {}
    if blocked.get("enabled"):
        from ui.lockout_screen import show_blocked

        show_blocked(str(blocked.get("contact") or "@lovemax"),
                     str(blocked.get("note") or ""))
        return 0

    # согласие показываем ДО лаунчера: пока не принято, окно не создаётся
    consent = service.settings.data.get("consent") or {}
    if not consent.get("accepted"):
        from ui.consent_screen import run_consent

        if not run_consent(service.settings):
            return 1

    # принудительное обновление: без него лаунчер не запускается
    try:
        from iskra import update as update_module

        manifest = str(service.settings.get("updates.url", "") or "").strip()
        if manifest:
            release = update_module.check(service.net, manifest)
            if release is not None and update_module.is_newer(release.version):
                from ui.update_screen import show_update

                applied = show_update(app=None, service=service, release=release,
                                      current_version=update_module.APP_VERSION)
                return 0 if applied else 1
    except Exception:  # noqa: BLE001
        pass

    app = App(service)

    # досылаем согласие, если в прошлый раз не было сети
    try:
        import platform as _platform
        import threading as _threading

        from iskra import consent as _consent

        config_path = service.settings.file
        install_id = str((service.settings.data.get("consent") or {}).get("install_id") or "")
        _threading.Thread(
            target=lambda: _consent.retry_pending(config_path, install_id, _platform.node()),
            daemon=True, name="iskra-consent-retry").start()
    except Exception:  # noqa: BLE001
        pass

    single.start_server(app._activation_state)
    app.mainloop()
    single.stop_server()
    return 0
