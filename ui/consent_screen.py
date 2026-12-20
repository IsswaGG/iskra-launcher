"""Экран первого запуска: дисклеймер и согласие.

Экран показывается ДО главного окна: пока согласие не принято, лаунчер
не создаётся вовсе.
"""

from __future__ import annotations

import platform
import threading
import tkinter as tk
import uuid

from iskra import consent as consent_module

from . import theme, widgets  # noqa: F401

DISCLAIMER = """Искра — лаунчер Minecraft

• Лаунчер бесплатный и распространяется «как есть».
• Автор не несёт ответственности за любые последствия: потерю миров,
  аккаунтов и данных, блокировки на серверах, сбои системы.
• Лаунчер не связан с Mojang и Microsoft.
• Вы сами отвечаете за соблюдение правил серверов.
• При первом запуске отправляются: идентификатор установки, имя
  компьютера и время согласия. Больше ничего не собирается.
• Аккаунты, сборки и миры хранятся только на вашем ПК."""

WIDTH = 640
HEIGHT = 660

_last_window = None


def _center(window, width: int = WIDTH, height: int = HEIGHT) -> None:
    window.update_idletasks()
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 3)
    window.geometry(f"{width}x{height}+{x}+{y}")


def _build(master, settings, done) -> None:
    """Собирает экран согласия внутри master; done(accepted) вызывается по итогу."""
    head = tk.Frame(master, bg=theme.BG)
    head.pack(fill="x", pady=(22, 0))
    from .chrome import SparkMark

    SparkMark(head, size=64, bg=theme.BG).pack()
    tk.Label(head, text="ИСКРА", bg=theme.BG, fg=theme.ACCENT,
             font=theme.font(20, "bold")).pack(pady=(8, 2))
    tk.Label(head, text="Перед первым запуском прочитай условия", bg=theme.BG,
             fg=theme.DIM, font=theme.font(9)).pack()

    body = widgets.Card(master, pad=18)
    body.pack(fill="both", expand=True, padx=24, pady=(16, 0))
    tk.Label(body.body, text=DISCLAIMER, bg=theme.SURFACE, fg=theme.TEXT,
             font=theme.font(9), justify="left", anchor="nw", wraplength=540).pack(
        fill="both", expand=True)

    footer = tk.Frame(master, bg=theme.BG)
    footer.pack(fill="x", padx=24, pady=14)
    agreed = tk.BooleanVar(value=False)
    widgets.Checkbox(footer, text="Я прочитал(а) и согласен(на)", variable=agreed).pack(anchor="w")

    button = widgets.Button(footer, "Продолжить", None, kind="primary", height=38, font_size=10)
    button.pack(anchor="e", pady=(12, 0))
    button.set_enabled(False)

    def sync(*_args) -> None:
        button.set_enabled(bool(agreed.get()))

    agreed.trace_add("write", sync)

    def on_continue() -> None:
        if not agreed.get():
            return
        install_id = str((settings.data.get("consent") or {}).get("install_id") or "")
        if not install_id:
            install_id = str(uuid.uuid4())
            settings.data.setdefault("consent", {})["install_id"] = install_id
        settings.save()
        config_path = settings.file
        pc_name = platform.node()

        def send() -> None:
            try:
                consent_module.accept(config_path, install_id, pc_name)
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=send, daemon=True, name="iskra-consent").start()
        done(True)

    button._command = on_continue
    master._consent_var = agreed
    master._consent_button = button


def run_consent(settings) -> bool:
    """Показывает согласие в отдельном окне до запуска лаунчера."""
    root = tk.Tk()
    root.withdraw()
    root.title("Искра — первый запуск")
    root.configure(bg=theme.BG)
    theme.apply_config(settings.data.get("appearance") or {})
    theme.setup(root)
    _center(root)
    root.resizable(False, False)

    result = {"accepted": False}
    global _last_window
    _last_window = root

    _build(root, settings, lambda ok: _finish(root, result, ok))

    def on_close() -> None:
        _finish(root, result, False)

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.deiconify()
    root.lift()
    try:
        root.attributes("-topmost", True)
        root.after(400, lambda: root.attributes("-topmost", False))
    except tk.TclError:
        pass
    root.mainloop()
    return bool(result["accepted"])


def _finish(root, result: dict, accepted: bool) -> None:
    result["accepted"] = accepted
    try:
        root.destroy()
    except tk.TclError:
        pass
    # после destroy нужен чистый default root и чистый кеш картинок
    try:
        from . import widgets as _widgets

        _widgets.reset_image_cache()
    except Exception:  # noqa: BLE001
        pass
    try:
        from iskra import icon as _icon

        _icon.reset_photo_cache()
    except Exception:  # noqa: BLE001
        pass
    try:
        tk._default_root = None  # noqa: SLF001
    except Exception:  # noqa: BLE001
        pass


def show(app) -> bool:
    """Экран согласия поверх готового приложения (для тестов и вызова из UI)."""
    window = tk.Toplevel(app)
    window.title("Искра — первый запуск")
    window.configure(bg=theme.BG)
    window.transient(app)
    window.resizable(False, False)
    _center(window)
    try:
        window.grab_set()
    except tk.TclError:
        pass
    result = {"accepted": False}
    global _last_window
    _last_window = window
    _build(window, app.service.settings, lambda ok: _close_window(window, result, ok))
    window.protocol("WM_DELETE_WINDOW", lambda: _close_window(window, result, False))
    window.wait_window()
    return bool(result["accepted"])


def _close_window(window, result: dict, accepted: bool) -> None:
    result["accepted"] = accepted
    try:
        window.destroy()
    except tk.TclError:
        pass
