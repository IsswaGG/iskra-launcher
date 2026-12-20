"""Короткое уведомление вместо блокирующего messagebox."""

from __future__ import annotations

import tkinter as tk

from . import theme


def notice(text: str, seconds: float = 4.0, title: str = "Искра") -> None:
    """Показывает небольшую плашку и закрывается сама (или по клику)."""
    root = tk.Tk()
    root.title(title)
    root.configure(bg=theme.BG)
    root.resizable(False, False)
    theme.setup(root)

    frame = tk.Frame(root, bg=theme.SURFACE, padx=22, pady=16)
    frame.pack(fill="both", expand=True, padx=2, pady=2)
    label = tk.Label(frame, text=text, bg=theme.SURFACE, fg=theme.TEXT,
                     font=theme.font(10), justify="left", wraplength=380)
    label.pack()

    root.update_idletasks()
    width = max(300, root.winfo_reqwidth())
    height = max(90, root.winfo_reqheight())
    x = (root.winfo_screenwidth() - width) // 2
    y = (root.winfo_screenheight() - height) // 3
    root.geometry(f"{width}x{height}+{x}+{y}")
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass

    def close(*_args) -> None:
        try:
            root.destroy()
        except tk.TclError:
            pass

    for widget in (root, frame, label):
        widget.bind("<Button-1>", close)
    root.bind("<Escape>", close)
    root.after(int(seconds * 1000), close)
    root.mainloop()
