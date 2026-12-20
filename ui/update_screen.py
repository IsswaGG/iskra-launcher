"""Экран принудительного обновления: без обновления лаунчер не запускается."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path

from iskra.util import human_size

from . import theme, widgets

CHANNEL_URL = "https://t.me/iskra_launcher"


def show_update(app, service, release, current_version: str) -> bool:
    """Показывает блокировщик. True — обновление запущено (процесс перезапустится)."""
    root = tk.Tk()
    root.title("Искра — требуется обновление")
    root.configure(bg=theme.BG)
    root.resizable(False, False)
    theme.setup(root)
    theme.apply_config(service.settings.data.get("appearance") or {})

    state = {"applied": False}
    log = Path(service.paths.logs_dir()) / "update.log"

    def write_log(text: str) -> None:
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass

    head = tk.Frame(root, bg=theme.BG)
    head.pack(fill="x", padx=26, pady=(22, 0))
    from .chrome import SparkMark

    SparkMark(head, size=56, bg=theme.BG).pack(side="left")
    titles = tk.Frame(head, bg=theme.BG)
    titles.pack(side="left", padx=12)
    tk.Label(titles, text="Требуется обновление", bg=theme.BG, fg=theme.TEXT,
             font=theme.font(17, "bold"), anchor="w").pack(anchor="w")
    tk.Label(titles, text=f"Версия {current_version} → {release.version}",
             bg=theme.BG, fg=theme.DIM, font=theme.font(9), anchor="w").pack(anchor="w")

    body = widgets.Card(root, pad=18)
    body.pack(fill="both", expand=True, padx=26, pady=(14, 0))

    size_text = human_size(release.size) if release.size else "размер неизвестен"
    tk.Label(body.body, text=f"Размер обновления: {size_text}", bg=theme.SURFACE,
             fg=theme.MUTED, font=theme.font(9), anchor="w").pack(anchor="w")

    tk.Label(body.body, text="Что нового", bg=theme.SURFACE, fg=theme.TEXT,
             font=theme.font(11, "bold"), anchor="w").pack(anchor="w", pady=(12, 4))
    notes = tk.Text(body.body, height=8, bg=theme.SURFACE_HI, fg=theme.TEXT,
                    font=theme.font(9), bd=0, highlightthickness=0, wrap="word")
    notes.insert("1.0", release.notes or "Список изменений не указан.")
    notes.configure(state="disabled")
    notes.pack(fill="both", expand=True)

    progress_row = tk.Frame(root, bg=theme.BG)
    progress_row.pack(fill="x", padx=26, pady=(10, 0))
    status = tk.Label(progress_row, text="Сначала сделаем резервную копию, потом обновим.",
                      bg=theme.BG, fg=theme.DIM, font=theme.font(8), anchor="w",
                      justify="left", wraplength=560)
    status.pack(fill="x")
    bar = tk.Canvas(progress_row, height=8, bg=theme.SURFACE_HI, highlightthickness=0, bd=0)
    bar.pack(fill="x", pady=(6, 0))
    fill = bar.create_rectangle(0, 0, 0, 8, fill=theme.ACCENT, outline="")

    def set_progress(done: int, total: int, text: str = "") -> None:
        width = max(1, bar.winfo_width())
        ratio = (done / total) if total else 0.0
        bar.coords(fill, 0, 0, int(width * max(0.0, min(1.0, ratio))), 8)
        if text:
            status.configure(text=text)
        root.update_idletasks()

    buttons = tk.Frame(root, bg=theme.BG)
    buttons.pack(fill="x", padx=26, pady=(12, 16))

    def run_update(source=None) -> None:
        from iskra import backup, update

        update_button.set_enabled(False)
        file_button.set_enabled(False)
        set_progress(0, 1, "Резервная копия…")
        full = bool(service.settings.get("backup.full", False))

        def work() -> None:
            try:
                path, size = backup.create_update_backup(
                    service, full=full,
                    on_progress=lambda d, t, c: root.after(0, set_progress, d, t,
                                                          f"Копия: {d} файлов"))
                root.after(0, set_progress, 1, 1,
                           f"Копия готова: {human_size(size)} ({path.name})")
                write_log(f"backup: {path} {size} bytes")

                if source is None:
                    root.after(0, set_progress, 0, 1, "Скачивание обновления…")
                    prepared = update.download(service.net, release,
                                               progress=lambda done, total: root.after(
                                                   0, set_progress, done, total,
                                                   f"Скачано {human_size(done)}"))
                else:
                    prepared = update.install_from_file(source)

                if not update.apply(prepared):
                    root.after(0, fail, "Не удалось запустить замену файла. "
                                        "Скачай новую версию из канала и запусти вручную.")
                    return
                state["applied"] = True
                write_log("apply: started")
                root.after(0, root.destroy)
            except Exception as exc:  # noqa: BLE001
                write_log(f"error: {exc!r}")
                root.after(0, fail, str(exc))

        threading.Thread(target=work, daemon=True).start()

    def fail(message: str) -> None:
        status.configure(text=f"Ошибка: {message}", fg=theme.RED)
        update_button.set_enabled(True)
        file_button.set_enabled(True)

    def pick_file() -> None:
        path = filedialog.askopenfilename(parent=root, title="Выбери новый Iskra.exe",
                                          filetypes=[("Искра", "Iskra*.exe"),
                                                     ("Все файлы", "*.*")])
        if path:
            run_update(Path(path))

    file_button = widgets.Button(buttons, "Обновить из файла…", pick_file, kind="primary",
                                 height=42, font_size=10, padx=18)
    file_button.pack(side="left")
    update_button = widgets.Button(buttons, "Обновить", lambda: run_update(None),
                                   kind="ghost", height=42, font_size=10, padx=18)
    update_button.pack(side="left", padx=(8, 0))

    from iskra import update as update_module

    if not update_module.can_apply():
        update_button.set_enabled(False)
        file_button.set_enabled(False)
        status.configure(text="Обновление возможно в установленной версии (Iskra.exe).",
                         fg=theme.YELLOW)

    link = tk.Label(buttons, text="Канал: t.me/iskra_launcher", bg=theme.BG,
                    fg=theme.ACCENT, font=theme.font(9), cursor="hand2")
    link.pack(side="right")
    link.bind("<Button-1>", lambda _e: _open(CHANNEL_URL))

    root.update_idletasks()
    width, height = 680, 560
    x = (root.winfo_screenwidth() - width) // 2
    y = (root.winfo_screenheight() - height) // 3
    root.geometry(f"{width}x{height}+{x}+{y}")
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass
    root.protocol("WM_DELETE_WINDOW", lambda: messagebox.showinfo(
        "Искра", "Без обновления лаунчер не запустится.", parent=root))
    root.mainloop()
    return bool(state["applied"])


def _open(url: str) -> None:
    try:
        import webbrowser

        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass
