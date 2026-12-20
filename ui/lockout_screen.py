"""Экран блокировки: «лаунчер требует обновление»."""

from __future__ import annotations

import tkinter as tk

from . import theme, widgets


def show_blocked(contact: str = "@lovemax", note: str = "") -> None:
    """Показывает блокирующий экран и возвращает управление только после закрытия."""
    root = tk.Tk()
    root.title("Искра — требуется обновление")
    root.configure(bg=theme.BG)
    root.resizable(False, False)
    theme.setup(root)

    head = tk.Frame(root, bg=theme.BG)
    head.pack(fill="x", pady=(26, 0))
    from .chrome import SparkMark

    SparkMark(head, size=60, bg=theme.BG).pack()
    tk.Label(head, text="ИСКРА", bg=theme.BG, fg=theme.ACCENT,
             font=theme.font(18, "bold")).pack(pady=(6, 0))

    body = widgets.Card(root, pad=20)
    body.pack(fill="both", expand=True, padx=26, pady=(18, 0))
    tk.Label(body.body, text="Лаунчер требует обновление", bg=theme.SURFACE,
             fg=theme.TEXT, font=theme.font(16, "bold"), anchor="w").pack(anchor="w")
    text = ("Эта версия больше не работает. Скачай новую у владельца и запусти её заново."
            if not note else note)
    tk.Label(body.body, text=text, bg=theme.SURFACE, fg=theme.MUTED,
             font=theme.font(9), anchor="w", justify="left",
             wraplength=520).pack(anchor="w", pady=(8, 0))
    link = tk.Label(body.body, text=f"Напишите в Telegram владельцу: {contact}",
                    bg=theme.SURFACE, fg=theme.ACCENT, font=theme.font(11, "bold"),
                    anchor="w", cursor="hand2")
    link.pack(anchor="w", pady=(16, 0))

    def copy_contact() -> None:
        try:
            root.clipboard_clear()
            root.clipboard_append(contact)
            hint.configure(text="ник скопирован в буфер обмена", fg=theme.GREEN)
        except tk.TclError:
            pass

    link.bind("<Button-1>", lambda _e: copy_contact())
    hint = tk.Label(body.body, text="", bg=theme.SURFACE, fg=theme.DIM,
                    font=theme.font(8), anchor="w")
    hint.pack(anchor="w", pady=(6, 0))

    footer = tk.Frame(root, bg=theme.BG)
    footer.pack(fill="x", padx=26, pady=16)
    widgets.Button(footer, "Закрыть", lambda: root.destroy(), kind="ghost",
                   height=36, font_size=9).pack(side="right")

    root.update_idletasks()
    width = 620
    height = max(420, root.winfo_reqheight() + 40)
    x = (root.winfo_screenwidth() - width) // 2
    y = (root.winfo_screenheight() - height) // 3
    root.geometry(f"{width}x{height}+{x}+{y}")
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
