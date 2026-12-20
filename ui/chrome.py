"""Тонкий скроллбар, ползунок и фоновая картинка."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from . import theme

ASSETS = Path(__file__).resolve().parent.parent / "assets"


class SlimScrollbar(tk.Canvas):
    """Минималистичный скроллбар: тонкая округлая полоска без стрелок."""

    def __init__(self, master, command=None, width: int = 8, bg: str | None = None) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, width=width, bg=self._bg, highlightthickness=0, bd=0,
                         cursor="hand2")
        self._command = command
        self._first = 0.0
        self._last = 1.0
        self._hover = False
        self._drag_y: int | None = None
        self._drag_first = 0.0
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e=None: self._set_hover(True))
        self.bind("<Leave>", lambda _e=None: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda _e=None: self._end_drag())

    def set(self, first, last) -> None:
        self._first = float(first)
        self._last = float(last)
        self._draw()

    def _set_hover(self, value: bool) -> None:
        if self._hover != value:
            self._hover = value
            self._draw()

    def _set_view(self, first: float) -> None:
        if self._command is None:
            return
        span = max(0.0, self._last - self._first)
        first = max(0.0, min(1.0 - span, first))
        self._command("moveto", f"{first:.5f}")

    def _press(self, event) -> None:
        height = max(1, self.winfo_height())
        span = max(0.02, self._last - self._first)
        top = self._first * height
        bottom = top + max(30, span * height)
        if not (top <= event.y <= bottom):
            self._set_view(event.y / height - span / 2)
        self._drag_y = event.y
        self._drag_first = self._first

    def _drag(self, event) -> None:
        if self._drag_y is None:
            return
        height = max(1, self.winfo_height())
        self._set_view(self._drag_first + (event.y - self._drag_y) / height)

    def _end_drag(self) -> None:
        self._drag_y = None

    def _draw(self) -> None:
        """Вариант B: скруглённый трек 8 px и скруглённый акцентный ползунок."""
        if not self.winfo_exists():
            return
        self.delete("all")
        height = self.winfo_height()
        width = self.winfo_width()
        if height <= 1 or width <= 1:
            return
        from .widgets import rounded_photo

        track = rounded_photo(width, height, max(2, width / 2), "#1B2130", self._bg)
        self._track_image = track
        self.create_image(0, 0, anchor="nw", image=track)
        span = self._last - self._first
        if span >= 0.995:
            return
        size = max(30, span * height)
        top = min(self._first * height, height - size)
        thumb = rounded_photo(max(1, width - 2), max(1, size - 2), max(2, (width - 2) / 2),
                              theme.ACCENT, "#1B2130")
        self._thumb_image = thumb
        self.create_image(1, top + 1, anchor="nw", image=thumb)


class Slider(tk.Canvas):
    """Горизонтальный ползунок (0..100 по умолчанию)."""

    def __init__(self, master, from_: int = 0, to: int = 100, variable=None,
                 width: int = 220, height: int = 26, bg: str | None = None,
                 command=None) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, width=width, height=height, bg=self._bg,
                         highlightthickness=0, bd=0, cursor="hand2", takefocus=0)
        self.from_ = from_
        self.to = to
        self.var = variable if variable is not None else tk.IntVar(value=from_)
        self._command = command
        self._width = width
        self._height = height
        self._pad = 10
        self._drag = False
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", lambda _e=None: self._end())
        self.var.trace_add("write", lambda *_a: self._draw())
        self._draw()

    def _value(self) -> int:
        try:
            return int(self.var.get())
        except (TypeError, ValueError):
            return self.from_

    def _fraction(self) -> float:
        span = max(1, self.to - self.from_)
        return max(0.0, min(1.0, (self._value() - self.from_) / span))

    def _set_from_x(self, x: float) -> None:
        width = max(1, self.winfo_width())
        fraction = (x - self._pad) / max(1, width - self._pad * 2)
        fraction = max(0.0, min(1.0, fraction))
        value = int(round(self.from_ + fraction * (self.to - self.from_)))
        if value != self._value():
            self.var.set(value)
            if self._command is not None:
                self._command(value)

    def _press(self, event) -> None:
        self._drag = True
        self._set_from_x(event.x)

    def _move(self, event) -> None:
        if self._drag:
            self._set_from_x(event.x)

    def _end(self) -> None:
        self._drag = False

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            return
        left, right = self._pad, width - self._pad
        middle = height / 2
        self.create_line(left, middle, right, middle, width=4, capstyle="round",
                         fill=theme.SURFACE_PRESS)
        thumb_x = left + (right - left) * self._fraction()
        if thumb_x > left + 1:
            self.create_line(left, middle, thumb_x, middle, width=4, capstyle="round",
                             fill=theme.ACCENT)
        self.create_oval(thumb_x - 7, middle - 7, thumb_x + 7, middle + 7,
                         fill=theme.ACCENT, outline="")


class Backdrop(tk.Canvas):
    """Фоновая картинка (или чёрный фон с логотипом) в шапке главной."""

    def __init__(self, master, height: int = 150, bg: str | None = None,
                 cache_dir: Path | None = None) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, height=height, bg=self._bg, highlightthickness=0, bd=0)
        self._height = height
        self._mode = "solid"
        self._path = ""
        self._opacity = 100
        self._photo = None
        self._logo = None
        self._key = None
        self._cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._load_logo()
        self.bind("<Configure>", lambda _e: self._render())

    def _load_logo(self) -> None:
        try:
            image = tk.PhotoImage(file=str(ASSETS / "iskra.png"))
            self._logo = image.subsample(2)
        except (tk.TclError, OSError):
            self._logo = None

    def configure_source(self, mode: str, path: str, opacity: int) -> None:
        key = (mode, str(path), int(opacity), self.winfo_width())
        if key == self._key:
            return
        self._key = key
        self._mode = mode
        self._path = str(path or "")
        self._opacity = int(opacity)
        self._render()

    def _render(self) -> None:
        if not self.winfo_exists():
            return
        width = max(1, self.winfo_width())
        height = self._height
        self.delete("all")
        self.create_rectangle(0, 0, width, height, fill=theme.BG, outline="")

        if self._mode == "image" and self._path:
            from iskra import images

            source = Path(self._path)
            if source.is_file():
                cache = self._cache_dir or source.parent
                quantised = max(64, (width // 32) * 32)
                key = images.cache_key(source, quantised, height, self._opacity, theme.BG)
                dest = Path(cache) / "bg" / f"bg-{key}.png"
                made = images.make_background(source, dest, quantised, height,
                                              self._opacity, theme.BG)
                if made is not None:
                    try:
                        self._photo = tk.PhotoImage(file=str(made))
                        self.create_image(0, 0, anchor="nw", image=self._photo)
                        return
                    except tk.TclError:
                        self._photo = None

        if self._logo is not None:
            self.create_image(width / 2, height / 2, image=self._logo)
        else:
            self.create_text(width / 2, height / 2, text="ИСКРА", fill=theme.ACCENT,
                             font=theme.font(28, "bold"))


class SparkMark(tk.Canvas):
    """Логотип-искра в цвете темы (та же картинка, что и в иконке приложения)."""

    def __init__(self, master, size: int = 54, bg: str | None = None) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, width=size, height=size, bg=self._bg,
                         highlightthickness=0, bd=0)
        self._size = size
        self._photo = None
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def _draw(self) -> None:
        from iskra import icon

        self.delete("all")
        photo = icon.spark_photo(theme.ACCENT, self._size)
        if photo is not None:
            self._photo = photo
            self.create_image(self._size / 2, self._size / 2, image=photo)
            return
        import math

        size = self._size
        center = size / 2

        def polygon(outer_k: float, inner_k: float) -> list[float]:
            points = []
            for index in range(8):
                angle = math.pi / 4 * index - math.pi / 2
                radius = size * (outer_k if index % 2 == 0 else inner_k)
                points.extend((center + radius * math.cos(angle),
                               center + radius * math.sin(angle)))
            return points

        self.create_polygon(*polygon(0.375, 0.100), fill=theme.ACCENT, outline="")
        self.create_polygon(*polygon(0.172, 0.055),
                            fill=theme.mix(theme.ACCENT, "#ffffff", 0.55), outline="")


def draw_nav_icon(canvas: tk.Canvas, kind: str, cx: float, cy: float, size: float,
                  color: str) -> None:
    """Рисует иконку навигации по центру (cx, cy) без отдельных виджетов."""
    import math

    half = size / 2
    if kind == "home":
        canvas.create_polygon(cx - half * 0.62, cy - half * 0.8,
                              cx + half * 0.85, cy,
                              cx - half * 0.62, cy + half * 0.8,
                              fill=color, outline="")
    elif kind == "versions":
        for index, factor in enumerate((1.0, 0.72, 0.88)):
            y = cy - half * 0.7 + index * half * 0.62
            canvas.create_rectangle(cx - half * 0.85, y,
                                    cx - half * 0.85 + size * factor, y + size * 0.16,
                                    fill=color, outline="")
    elif kind == "instances":
        canvas.create_rectangle(cx - half * 0.9, cy - half * 0.85,
                                cx - half * 0.05, cy - half * 0.05, fill=color, outline="")
        canvas.create_rectangle(cx - half * 0.35, cy - half * 0.05,
                                cx + half * 0.9, cy + half * 0.85, fill=color, outline="")
    else:
        canvas.create_oval(cx - half * 0.8, cy - half * 0.8, cx + half * 0.8, cy + half * 0.8,
                           outline=color, width=2)
        canvas.create_oval(cx - half * 0.25, cy - half * 0.25,
                           cx + half * 0.25, cy + half * 0.25, fill=color, outline="")
        for index in range(6):
            angle = math.pi / 3 * index
            x1 = cx + math.cos(angle) * half * 0.85
            y1 = cy + math.sin(angle) * half * 0.85
            x2 = cx + math.cos(angle) * half * 1.15
            y2 = cy + math.sin(angle) * half * 1.15
            canvas.create_line(x1, y1, x2, y2, fill=color, width=2, capstyle="round")


class NavIcon(tk.Canvas):
    """Маленькие иконки навигации, цвет берётся из темы."""

    def __init__(self, master, kind: str, size: int = 16, color: str = "#ffffff",
                 bg: str | None = None) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, width=size, height=size, bg=self._bg,
                         highlightthickness=0, bd=0)
        self._kind = kind
        self._size = size
        self._color = color
        self._draw()

    def set_color(self, color: str) -> None:
        if color != self._color:
            self._color = color
            self._draw()

    def _draw(self) -> None:
        self.delete("all")
        s = self._size
        c = self._color
        if self._kind == "home":
            self.create_polygon(s * 0.28, s * 0.2, s * 0.82, s * 0.5, s * 0.28, s * 0.8,
                                fill=c, outline="")
        elif self._kind == "versions":
            for index, width in enumerate((0.74, 0.56, 0.68)):
                y = s * (0.24 + index * 0.26)
                self.create_rectangle(s * 0.14, y, s * (0.14 + width), y + s * 0.14,
                                      fill=c, outline="")
        elif self._kind == "instances":
            self.create_rectangle(s * 0.14, s * 0.16, s * 0.6, s * 0.52, fill=c, outline="")
            self.create_rectangle(s * 0.4, s * 0.48, s * 0.86, s * 0.84, fill=c, outline="")
        else:
            self.create_oval(s * 0.2, s * 0.2, s * 0.8, s * 0.8, outline=c, width=2)
            self.create_oval(s * 0.42, s * 0.42, s * 0.58, s * 0.58, fill=c, outline="")
            import math
            for index in range(6):
                angle = math.pi / 3 * index
                x1 = s * 0.5 + math.cos(angle) * s * 0.32
                y1 = s * 0.5 + math.sin(angle) * s * 0.32
                x2 = s * 0.5 + math.cos(angle) * s * 0.44
                y2 = s * 0.5 + math.sin(angle) * s * 0.44
                self.create_line(x1, y1, x2, y2, fill=c, width=2, capstyle="round")


def show_popup(parent, x_root: int, y_root: int, items, width: int = 230) -> None:
    """Всплывающее меню без системной рамки (в стиле лаунчера)."""
    from . import widgets

    window = tk.Toplevel(parent)
    window.withdraw()
    window.overrideredirect(True)
    window.configure(bg=theme.BORDER)
    rows = [item for item in items]
    height = sum(30 if item is not None else 9 for item in rows) + 8
    window.geometry(f"{width}x{height}+{x_root}+{y_root}")
    try:
        widgets.track_popup_at(window, parent, x_root, y_root)
    except Exception:  # noqa: BLE001
        pass
    frame = tk.Frame(window, bg=theme.SURFACE_HI)
    frame.pack(fill="both", expand=True, padx=1, pady=1)
    body = tk.Frame(frame, bg=theme.SURFACE_HI)
    body.pack(fill="both", expand=True)

    def close() -> None:
        try:
            window.grab_release()
        except Exception:  # noqa: BLE001
            pass
        window.destroy()

    for item in rows:
        if item is None:
            line = tk.Frame(body, bg=theme.BORDER, height=1)
            line.pack(fill="x", padx=8, pady=4)
            continue
        label, callback = item
        row = tk.Frame(body, bg=theme.SURFACE_HI, cursor="hand2")
        row.pack(fill="x")
        text = tk.Label(row, text=label, bg=theme.SURFACE_HI, fg=theme.TEXT, anchor="w",
                        font=theme.font(10), padx=12, pady=6)
        text.pack(fill="x")

        def choose(_event=None, cb=callback):
            close()
            cb()

        for widget in (row, text):
            widget.bind("<Button-1>", choose)
        row.bind("<Enter>", lambda _e, r=row, l=text: (
            r.configure(bg=theme.SURFACE_PRESS), l.configure(bg=theme.SURFACE_PRESS)))
        row.bind("<Leave>", lambda _e, r=row, l=text: (
            r.configure(bg=theme.SURFACE_HI), l.configure(bg=theme.SURFACE_HI)))

    window.deiconify()

    def outside(event):
        if 0 <= event.x <= window.winfo_width() and 0 <= event.y <= window.winfo_height():
            return
        close()

    window.bind("<Button-1>", outside, add="+")
    window.bind("<Escape>", lambda _e=None: close())
    window.bind("<FocusOut>", lambda _e=None: window.after(100, close))
    try:
        window.grab_set()
        window.focus_force()
    except tk.TclError:
        pass
