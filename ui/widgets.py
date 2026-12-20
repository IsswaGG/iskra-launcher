"""Базовые виджеты: сглаженные кнопки, выпадающие списки, плавная прокрутка."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from . import theme
from .chrome import Backdrop, SlimScrollbar, Slider

# --- изображения -----------------------------------------------------------
_IMAGES: dict[tuple, tk.PhotoImage] = {}


def clear_images() -> None:
    """Сбрасывает кэш сглаженных картинок при смене темы."""
    _IMAGES.clear()


def _rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def blend(color_a: str, color_b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ra, ga, ba = _rgb(color_a)
    rb, gb, bb = _rgb(color_b)
    return "#%02x%02x%02x" % (
        round(ra + (rb - ra) * t),
        round(ga + (gb - ga) * t),
        round(ba + (bb - ba) * t),
    )


def reset_image_cache() -> None:
    """Сбрасывает кеш картинок: после смены Tk-окна старые PhotoImage недействительны."""
    _IMAGES.clear()


def rounded_photo(width: int, height: int, radius: float, fill: str, background: str) -> tk.PhotoImage:
    """Скруглённый прямоугольник со сглаженными краями.

    Края считаются аналитически по расстоянию до границы: Tk сам сглаживать
    не умеет, из-за чего «пилюли» кнопок выглядели рваными.
    """
    w = max(1, int(width))
    h = max(1, int(height))
    key = (w, h, round(float(radius), 1), fill, background)
    cached = _IMAGES.get(key)
    if cached is not None:
        return cached

    r = max(0.0, min(float(radius), w / 2.0, h / 2.0))
    half_w, half_h = w / 2.0, h / 2.0
    inner_x, inner_y = half_w - r, half_h - r
    fr, fg_, fb = _rgb(fill)
    br, bg_, bb = _rgb(background)
    sqrt = math.sqrt
    rows: list[str] = []

    for y in range(h):
        py = y + 0.5 - half_h
        ay = abs(py) - inner_y
        my = ay if ay > 0 else 0.0
        row: list[str] = []
        append = row.append
        for x in range(w):
            px = x + 0.5 - half_w
            ax = abs(px) - inner_x
            if ax <= 0 and ay <= 0:
                append(fill)
                continue
            mx = ax if ax > 0 else 0.0
            distance = sqrt(mx * mx + my * my) + min(max(ax, ay), 0.0) - r
            cover = 0.5 - distance
            if cover >= 1.0:
                append(fill)
            elif cover <= 0.0:
                append(background)
            else:
                append("#%02x%02x%02x" % (
                    round(br + (fr - br) * cover),
                    round(bg_ + (fg_ - bg_) * cover),
                    round(bb + (fb - bb) * cover),
                ))
        rows.append(" ".join(row))

    image = tk.PhotoImage(width=w, height=h)
    image.put("{" + "} {".join(rows) + "}")
    _IMAGES[key] = image
    return image


_TRACKED_POPUPS: list[tuple[tk.Toplevel, tk.Widget, int, int]] = []


def track_popup(window: tk.Toplevel, anchor: tk.Widget) -> None:
    """Запоминает меню, чтобы оно ехало вместе с лаунчером."""
    try:
        dx = window.winfo_rootx() - anchor.winfo_rootx()
        dy = window.winfo_rooty() - anchor.winfo_rooty()
    except tk.TclError:
        return
    _TRACKED_POPUPS.append((window, anchor, dx, dy))

    def forget(_event=None, w=window) -> None:
        if _event is not None and getattr(_event, "widget", None) is not w:
            return
        global _TRACKED_POPUPS
        _TRACKED_POPUPS = [item for item in _TRACKED_POPUPS if item[0] is not w]

    window.bind("<Destroy>", forget, add="+")


def track_popup_at(window: tk.Toplevel, anchor: tk.Widget, x_root: int, y_root: int) -> None:
    """Регистрирует меню с готовыми экранными координатами."""
    try:
        dx = x_root - anchor.winfo_rootx()
        dy = y_root - anchor.winfo_rooty()
    except tk.TclError:
        return
    _TRACKED_POPUPS.append((window, anchor, dx, dy))

    def forget(_event=None, w=window) -> None:
        if _event is not None and getattr(_event, "widget", None) is not w:
            return
        global _TRACKED_POPUPS
        _TRACKED_POPUPS = [item for item in _TRACKED_POPUPS if item[0] is not w]

    window.bind("<Destroy>", forget, add="+")


def tracked_windows() -> list:
    return [item[0] for item in _TRACKED_POPUPS]


def close_popups(except_path: str = "") -> None:
    """Закрывает все всплывающие меню (кроме окна, путь которого передан)."""
    for window in tracked_windows():
        try:
            if not window.winfo_exists():
                continue
            if except_path and str(window) == except_path:
                continue
            closer = getattr(window, "_iskra_close", None)
            if callable(closer):
                closer()
            else:
                window.destroy()
        except tk.TclError:
            continue


def is_tracked(window) -> bool:
    return any(item[0] is window for item in _TRACKED_POPUPS)


def reposition_popups() -> None:
    """Сдвигает открытые меню вслед за окном лаунчера."""
    for window, anchor, dx, dy in list(_TRACKED_POPUPS):
        try:
            if not window.winfo_exists() or not anchor.winfo_exists():
                continue
            if str(window.state()) == "withdrawn":
                continue
            window.geometry(f"+{anchor.winfo_rootx() + dx}+{anchor.winfo_rooty() + dy}")
        except tk.TclError:
            continue


def _draw_sliders(canvas) -> None:
    """Ровная иконка «ползунки»: две линии и круглые ручки по центру кнопки."""
    try:
        width = canvas.winfo_width()
        height = canvas.winfo_height()
    except Exception:  # noqa: BLE001
        return
    if width <= 1 or height <= 1:
        return
    canvas.delete("icon")
    cx, cy = width / 2, height / 2
    left, right = cx - 7, cx + 7
    y1, y2 = cy - 4, cy + 4
    for y, knob_x in ((y1, cx - 4), (y2, cx + 4)):
        canvas.create_line(left, y, right, y, fill=theme.DIM, width=2,
                           capstyle="round", tags="icon")
        canvas.create_oval(knob_x - 2.6, y - 2.6, knob_x + 2.6, y + 2.6,
                           fill=theme.TEXT, outline="", tags="icon")


class Button(tk.Canvas):
    KINDS = ("primary", "ghost", "subtle", "danger", "success", "outline", "plate")

    @staticmethod
    def _kind_colors(kind: str):
        palette = {
            "primary": (theme.ACCENT, theme.ACCENT_HOVER, theme.ACCENT_PRESS, theme.ACCENT_TEXT),
            "ghost": (theme.SURFACE_HI, theme.SURFACE_PRESS, theme.SURFACE_PRESS, theme.TEXT),
            "subtle": (theme.SURFACE, theme.SURFACE_HI, theme.SURFACE_HI, theme.TEXT),
            "danger": (theme.mix(theme.BG, theme.RED, 0.22),
                       theme.mix(theme.BG, theme.RED, 0.34),
                       theme.mix(theme.BG, theme.RED, 0.34), theme.RED),
            "success": (theme.mix(theme.BG, theme.GREEN, 0.22),
                        theme.mix(theme.BG, theme.GREEN, 0.34),
                        theme.mix(theme.BG, theme.GREEN, 0.34), theme.GREEN),
            "outline": (theme.BG, theme.SURFACE_HI, theme.SURFACE_HI, theme.TEXT),
            "plate": (theme.mix(theme.SURFACE, "#ffffff", 0.06),
                      theme.mix(theme.SURFACE, "#ffffff", 0.14),
                      theme.mix(theme.SURFACE, "#ffffff", 0.14), theme.MUTED),
        }
        return palette.get(kind, palette["ghost"])

    def __init__(self, master, text: str = "", command=None, kind: str = "ghost",
                 width: int | None = None, height: int = 36, radius: int = 10,
                 font_size: int = 10, bold: bool = True, padx: int = 18,
                 bg: str | None = None, glyph: str | None = None,
                 overlay=None) -> None:
        self._bg = bg or master.cget("bg")
        self._overlay = overlay
        self._font = theme.font(font_size, "bold" if bold else "normal")
        self._padx = padx
        self._fixed_width = width is not None
        self._width = width or self._measure(text)
        super().__init__(master, width=self._width, height=height, bg=self._bg,
                         highlightthickness=0, bd=0, cursor="hand2", takefocus=0)
        self._kind = kind if kind in self.KINDS else "ghost"
        self._command = command
        self._enabled = True
        self._height = height
        self._radius = radius
        self._text = text
        self._glyph = glyph
        self._blend = 0.0
        self._blend_target = 0.0
        self._blend_running = False
        self._pressed = False
        self._paint()
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    # --- размеры -----------------------------------------------------------
    def _measure(self, text: str) -> int:
        try:
            measure = tkfont.Font(font=self._font)
            return max(64, measure.measure(text) + self._padx * 2)
        except tk.TclError:
            return max(64, len(text) * 9 + self._padx * 2)

    # --- отрисовка ---------------------------------------------------------
    def _paint(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        base, hover, press, fg = self._kind_colors(self._kind)
        if not self._enabled:
            fill, fg = theme.SURFACE_HI, theme.DIM
        elif self._pressed:
            fill = press
        else:
            fill = blend(base, hover, self._blend)
        image = rounded_photo(int(self._width), int(self._height), self._radius, fill, self._bg)
        self.create_image(0, 0, anchor="nw", image=image)
        if self._glyph:
            self._paint_glyph(fg)
        else:
            self.create_text(self._width / 2, self._height / 2 + 1, text=self._text,
                             fill=fg, font=self._font)
        if self._overlay is not None:
            self._overlay()

    def _paint_glyph(self, color: str) -> None:
        """Векторные иконки — ровно по центру, без сдвигов шрифта."""
        cx = int(round(self._width / 2))
        cy = int(round(self._height / 2))
        size = max(4, int(round(min(self._width, self._height) * 0.27)))
        width = 3 if size >= 6 else 2
        if self._glyph == "x":
            self.create_line(cx - size, cy - size, cx + size, cy + size, fill=color,
                             width=width, capstyle="round")
            self.create_line(cx - size, cy + size, cx + size, cy - size, fill=color,
                             width=width, capstyle="round")
        elif self._glyph == "plus":
            self.create_line(cx - size, cy, cx + size, cy, fill=color,
                             width=width, capstyle="round")
            self.create_line(cx, cy - size, cx, cy + size, fill=color,
                             width=width, capstyle="round")
        elif self._glyph == "check":
            self.create_line(cx - size, cy, cx - size * 0.2, cy + size * 0.8,
                             cx + size, cy - size * 0.8, fill=color, width=width,
                             capstyle="round", joinstyle="round")

    # --- плавная подсветка --------------------------------------------------
    def _animate(self, target: float) -> None:
        self._blend_target = target
        if self._blend_running:
            return
        self._blend_running = True
        self._animate_step()

    def _animate_step(self) -> None:
        if not self.winfo_exists():
            self._blend_running = False
            return
        delta = self._blend_target - self._blend
        if abs(delta) < 0.08:
            self._blend = self._blend_target
            self._paint()
            self._blend_running = False
            return
        self._blend += delta * 0.45
        self._paint()
        self.after(16, self._animate_step)

    # --- API ---------------------------------------------------------------
    def set_text(self, text: str) -> None:
        self._text = text
        if not self._fixed_width:
            new_width = self._measure(text)
            if new_width != self._width:
                self._width = new_width
                self.configure(width=new_width)
        self._paint()

    def set_kind(self, kind: str) -> None:
        if kind in self.KINDS:
            self._kind = kind
            self._paint()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._pressed = False
        self.configure(cursor="hand2" if enabled else "arrow")
        self._paint()

    # --- события ------------------------------------------------------------
    def _on_enter(self, _event=None):
        if self._enabled:
            self._animate(1.0)

    def _on_leave(self, _event=None):
        self._pressed = False
        if self._enabled:
            self._animate(0.0)

    def _on_press(self, _event=None):
        if self._enabled:
            self._pressed = True
            self._paint()

    def _on_release(self, event=None):
        if not self._enabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._paint()
        inside = True
        if event is not None:
            inside = 0 <= event.x <= self._width and 0 <= event.y <= self._height
        if was_pressed and inside and self._command is not None:
            self._command()


class IconButton(Button):
    def __init__(self, master, text: str, command=None, size: int = 34, **kwargs) -> None:
        super().__init__(master, text=text, command=command, width=size, height=size,
                         radius=8, font_size=12, padx=0, **kwargs)


class Card(tk.Frame):
    def __init__(self, master, pad: int = 18, bg: str | None = None,
                 border: str | None = None) -> None:
        bg = bg or theme.SURFACE
        border = border or theme.BORDER
        super().__init__(master, bg=bg, highlightthickness=1,
                         highlightbackground=border, highlightcolor=border, bd=0)
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)


class Divider(tk.Frame):
    def __init__(self, master, color: str | None = None) -> None:
        super().__init__(master, bg=color or theme.BORDER, height=1)


class Badge(tk.Canvas):
    """Скруглённая плашка с текстом."""

    def __init__(self, master, text: str, fg: str | None = None, bg: str | None = None,
                 size: int = 9) -> None:
        self._font = theme.font(size, "bold")
        try:
            width = tkfont.Font(font=self._font).measure(text) + 20
        except tk.TclError:
            width = len(text) * 8 + 20
        self._bg = master.cget("bg")
        self._width = max(30, width)
        self._height = 22
        super().__init__(master, width=self._width, height=self._height, bg=self._bg,
                         highlightthickness=0, bd=0)
        self._text = text
        self._fg = fg or theme.ACCENT
        self._fill = bg or theme.mix(theme.SURFACE, theme.ACCENT, 0.16)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        image = rounded_photo(self._width, self._height, 7, self._fill, self._bg)
        self.create_image(0, 0, anchor="nw", image=image)
        self.create_text(self._width / 2, self._height / 2, text=self._text,
                         fill=self._fg, font=self._font)

    def set_text(self, text: str) -> None:
        self._text = text
        try:
            width = tkfont.Font(font=self._font).measure(text) + 20
        except tk.TclError:
            width = len(text) * 8 + 20
        self._width = max(30, width)
        self.configure(width=self._width)
        self._draw()

    def set_color(self, fg: str | None = None, fill: str | None = None) -> None:
        if fg:
            self._fg = fg
        if fill:
            self._fill = fill
        self._draw()


class ScrollFrame(tk.Frame):
    """Прокручиваемая область с инерционным (плавным) скроллом."""

    def __init__(self, master, bg: str | None = None, scrollbar: bool = True) -> None:
        bg = bg or theme.BG
        super().__init__(master, bg=bg)
        self._bg = bg
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        if scrollbar:
            self.scrollbar = SlimScrollbar(self, command=self.canvas.yview, bg=bg)
            self.scrollbar.pack(side="right", fill="y", padx=(2, 0))
            self.canvas.configure(yscrollcommand=self._on_scroll)
        else:
            self.scrollbar = None
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body.bind("<Configure>", self._on_body)
        self.canvas.bind("<Configure>", self._on_canvas)
        self._target = 0.0
        self._animating = False

    def _on_body(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)

    def _on_scroll(self, first, last):
        if self.scrollbar is not None:
            self.scrollbar.set(first, last)

    def scroll(self, delta: int) -> None:
        first, last = self.canvas.yview()
        view = max(last - first, 0.02)
        step = (delta / 120.0) * view * 0.45
        base = self._target if self._animating else first
        self._target = max(0.0, min(1.0, base - step))
        if not self._animating:
            self._animating = True
            self._tick()

    def _tick(self) -> None:
        if not self.winfo_exists():
            return
        current = self.canvas.yview()[0]
        diff = self._target - current
        if abs(diff) < 0.0015:
            self.canvas.yview_moveto(self._target)
            self._animating = False
            return
        self.canvas.yview_moveto(current + diff * 0.32)
        self.after(16, self._tick)

    def to_top(self) -> None:
        self._animating = False
        self._target = 0.0
        self.canvas.yview_moveto(0)


class ProgressBar(tk.Canvas):
    def __init__(self, master, height: int = 8, bg: str | None = None) -> None:
        super().__init__(master, height=height, bg=bg or master.cget("bg"),
                         highlightthickness=0, bd=0)
        self._height = height
        self._value = 0.0
        self._target = 0.0
        self._animating = False
        self.bind("<Configure>", lambda _e: self._draw())

    def set_fraction(self, value: float) -> None:
        self._target = max(0.0, min(1.0, float(value or 0)))
        if not self._animating:
            self._animating = True
            self._tick()

    def _tick(self) -> None:
        if not self.winfo_exists():
            return
        diff = self._target - self._value
        if abs(diff) < 0.002:
            self._value = self._target
            self._draw()
            self._animating = False
            return
        self._value += diff * 0.25
        self._draw()
        self.after(16, self._tick)

    def _draw(self) -> None:
        width = self.winfo_width()
        if width <= 1:
            return
        self.delete("all")
        radius = self._height / 2
        background = self.master.cget("bg")
        self.create_image(0, 0, anchor="nw",
                          image=rounded_photo(width, self._height, radius, theme.SURFACE_HI, background))
        if self._value > 0:
            filled = max(self._height, width * self._value)
            self.create_image(0, 0, anchor="nw",
                              image=rounded_photo(int(filled), self._height, radius,
                                                  theme.ACCENT, background))


class Entry(tk.Frame):
    def __init__(self, master, textvariable=None, width: int = 30, show: str | None = None,
                 placeholder: str = "", icon: bool = False) -> None:
        super().__init__(master, bg=theme.SURFACE_HI, highlightthickness=1,
                         highlightbackground=theme.BORDER, highlightcolor=theme.ACCENT, bd=0)
        self.var = textvariable or tk.StringVar()
        if icon:
            canvas = tk.Canvas(self, width=14, height=14, bg=theme.SURFACE_HI,
                               highlightthickness=0, bd=0)
            canvas.pack(side="left", padx=(9, 0))
            canvas.create_oval(2, 2, 10, 10, outline=theme.DIM, width=1)
            canvas.create_line(10, 10, 13, 13, fill=theme.DIM, width=1)
        self.entry = tk.Entry(self, textvariable=self.var, bd=0, relief="flat",
                              bg=theme.SURFACE_HI, fg=theme.TEXT, insertbackground=theme.TEXT,
                              width=width, font=theme.font(10), highlightthickness=0)
        if show:
            self.entry.configure(show=show)
        self.entry.pack(side="left", fill="x", expand=True, padx=(6 if icon else 10, 10), pady=7)
        self.entry.bind("<FocusIn>", lambda _e=None: self.configure(highlightbackground=theme.ACCENT))
        self.entry.bind("<FocusOut>", lambda _e=None: self.configure(highlightbackground=theme.BORDER))

    def get(self) -> str:
        return self.var.get()

    def set(self, value) -> None:
        self.var.set(value)

    def bind_return(self, callback) -> None:
        self.entry.bind("<Return>", lambda _e: callback())


class Select(tk.Frame):
    """Выпадающий список в стиле лаунчера (замена ttk.Combobox)."""

    ROW_HEIGHT = 30
    MAX_ROWS = 11

    def __init__(self, master, values=None, textvariable=None, width: int = 20,
                 height: int = 34, on_change=None, placeholder: str = "—",
                 search: bool = False, format_menu: bool = False, **kwargs) -> None:
        super().__init__(master, bg=master.cget("bg"))
        self._values: list[str] = [str(item) for item in (values or [])]
        self.var = textvariable if textvariable is not None else tk.StringVar()
        self._on_change = on_change
        self._placeholder = placeholder
        self._height_px = height
        self._px_width = kwargs.pop("px_width", None) or max(120, int(width) * 8 + 42)
        self._bg = master.cget("bg")
        self._search = bool(search)
        self._format_menu = bool(format_menu)
        self._order = "builds"
        self._filter = "builds"
        self._query = ""
        self._body = None
        self.canvas = tk.Canvas(self, width=self._px_width, height=self._height_px,
                                bg=self._bg, highlightthickness=0, bd=0,
                                cursor="hand2", takefocus=0)
        self.canvas.pack()
        self._popup: tk.Toplevel | None = None
        self._blend = 0.0
        self._blend_target = 0.0
        self._blend_running = False
        self._image = None
        self._paint()
        self.canvas.bind("<Button-1>", lambda _e=None: self._toggle())
        self.canvas.bind("<Enter>", lambda _e=None: self._animate(1.0))
        self.canvas.bind("<Leave>", lambda _e=None: self._animate(0.0))
        self.var.trace_add("write", lambda *_a: self._paint_text())

    # --- отрисовка ---------------------------------------------------------
    def _paint(self) -> None:
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        fill = blend(theme.SURFACE_HI, theme.SURFACE_PRESS, self._blend)
        self._image = rounded_photo(self._px_width, self._height_px, 9, fill, self._bg)
        self.canvas.create_image(0, 0, anchor="nw", image=self._image)
        self._text_id = self.canvas.create_text(
            12, self._height_px / 2, anchor="w", text="",
            fill=theme.TEXT, font=theme.font(10))
        self.canvas.create_text(self._px_width - 14, self._height_px / 2 + 1, anchor="e",
                                text="▾", fill=theme.MUTED, font=theme.font(9))
        self._paint_text()

    def _paint_text(self) -> None:
        if not self.winfo_exists():
            return
        value = self.var.get()
        self.canvas.itemconfigure(self._text_id, text=value or self._placeholder,
                                  fill=theme.TEXT if value else theme.DIM)

    def _animate(self, target: float) -> None:
        self._blend_target = target
        if self._blend_running:
            return
        self._blend_running = True
        self._animate_step()

    def _animate_step(self) -> None:
        if not self.winfo_exists():
            self._blend_running = False
            return
        delta = self._blend_target - self._blend
        if abs(delta) < 0.08:
            self._blend = self._blend_target
            self._paint()
            self._blend_running = False
            return
        self._blend += delta * 0.45
        self._paint()
        self.after(16, self._animate_step)

    # --- совместимость с ttk.Combobox --------------------------------------
    def configure(self, **kwargs):
        if "values" in kwargs:
            self._values = [str(item) for item in (kwargs.pop("values") or [])]
        kwargs.pop("state", None)
        kwargs.pop("font", None)
        kwargs.pop("height", None)
        super().configure(**kwargs)
        return self

    config = configure

    def bind(self, sequence=None, func=None, add=None):
        if sequence == "<<ComboboxSelected>>":
            self._on_change = func
            return None
        return super().bind(sequence, func, add)

    def get(self) -> str:
        return self.var.get()

    def set(self, value) -> None:
        self.var.set("" if value is None else str(value))

    @staticmethod
    def _is_separator(value: str) -> bool:
        return str(value).startswith("__sep__")

    def current(self) -> int:
        try:
            return self._values.index(self.var.get())
        except ValueError:
            return -1

    # --- выпадающий список --------------------------------------------------
    def _toggle(self) -> None:
        if self._popup is not None:
            self._close()
        else:
            self._open()

    def _open(self) -> None:
        if not self._values:
            return
        self._query = ""
        close_popups()
        window = tk.Toplevel(self)
        window.withdraw()
        window.overrideredirect(True)
        window.configure(bg=theme.BORDER)
        try:
            window.attributes("-topmost", True)
        except tk.TclError:
            pass

        width = max(self._px_width, 300) if self._search else self._px_width
        rows = min(len(self._values), self.MAX_ROWS)
        height = rows * self.ROW_HEIGHT + 8
        if self._search:
            height += 44
        x = self.canvas.winfo_rootx()
        y = self.canvas.winfo_rooty() + self._height_px + 4
        window.geometry(f"{width}x{height}+{x}+{y}")

        frame = tk.Frame(window, bg=theme.SURFACE_HI)
        frame.pack(fill="both", expand=True, padx=1, pady=1)

        if self._search:
            search_row = tk.Frame(frame, bg=theme.SURFACE_HI)
            search_row.pack(fill="x", padx=8, pady=(8, 4))
            if self._format_menu:
                self._format_button = Button(
                    search_row, "", self._open_format_menu,
                    kind="subtle", width=28, height=28, radius=14, font_size=10, padx=0,
                    overlay=lambda: getattr(self, "_format_button", None) is not None and _draw_sliders(self._format_button))
                self._format_button.pack(side="right", padx=(6, 0))
                self._format_button.bind(
                    "<Configure>", lambda _e: self._format_button._paint(), add="+")
            self._search_var = tk.StringVar()
            entry = tk.Entry(search_row, textvariable=self._search_var, bd=0,
                             relief="flat", bg=theme.SURFACE_HI, fg=theme.DIM,
                             insertbackground=theme.TEXT, font=theme.font(9),
                             highlightthickness=1, highlightbackground=theme.BORDER,
                             highlightcolor=theme.ACCENT)
            entry.pack(side="left", fill="x", expand=True, ipady=6, padx=1)
            placeholder = "Поиск"
            entry.insert(0, placeholder)
            entry._placeholder = placeholder
            entry._placeholder_on = True
            entry.icursor(0)

            def clear_on_focus(_event=None) -> None:
                if getattr(entry, "_placeholder_on", False):
                    entry._placeholder_on = False
                    entry.delete(0, "end")
                    entry.configure(fg=theme.TEXT)

            def restore_placeholder(_event=None) -> None:
                if not entry.get():
                    entry._placeholder_on = True
                    entry.insert(0, placeholder)
                    entry.configure(fg=theme.DIM)
                else:
                    entry._placeholder_on = False

            entry.bind("<FocusIn>", clear_on_focus, add="+")
            entry.bind("<FocusOut>", restore_placeholder, add="+")
            self._search_var.trace_add("write", lambda *_a: self._on_query())
            self._search_entry = entry

        body = ScrollFrame(frame, bg=theme.SURFACE_HI, scrollbar=len(self._values) > rows)
        body.pack(fill="both", expand=True, pady=(0, 2))
        self._body = body.body


        self._fill_rows()
        window.deiconify()
        self._reveal(window, width, height, x, y)
        window._iskra_close = self._close
        track_popup_at(window, self.canvas, x, y)
        self._popup = window
        try:
            window.grab_set()
            window.focus_force()
        except tk.TclError:
            pass
        window.bind("<Escape>", lambda _e=None: self._close())
        window.bind("<Button-1>", self._outside_click)

    def _open_format_menu(self) -> None:
        button = getattr(self, "_format_button", None)
        if button is None:
            return
        window = tk.Toplevel(self)
        window.withdraw()
        window.overrideredirect(True)
        window.configure(bg=theme.BORDER)
        try:
            window.attributes("-topmost", True)
        except tk.TclError:
            pass
        rows = 6
        width = 230
        height = rows * 28 + 16
        x = button.winfo_rootx() + button.winfo_width() + 6
        y = button.winfo_rooty() - height + button.winfo_height()
        window.geometry(f"{width}x{height}+{x}+{y}")
        frame = tk.Frame(window, bg=theme.SURFACE_HI)
        frame.pack(fill="both", expand=True, padx=1, pady=1)

        def item(text: str, command=None, active: bool = False, dim: bool = False) -> None:
            bg = theme.SURFACE_HI
            label = tk.Label(frame, text=text, bg=bg, anchor="w", padx=12, pady=4,
                             fg=theme.DIM if dim else (theme.ACCENT if active else theme.TEXT),
                             font=theme.font(9, "bold" if active else "normal"),
                             cursor="hand2" if command else "arrow")
            label.pack(fill="x")
            if command is not None:
                label.bind("<Button-1>", lambda _e=None: (command(), window.destroy()))

        item("Отформатировать по", dim=True)
        item("по версии", lambda: self._set_format("order", "versions", show_all=True),
             active=self._order == "versions" and self._filter == "all")
        item("по сборке", lambda: self._set_format("order", "builds", show_all=True),
             active=self._order == "builds" and self._filter == "all")
        line = tk.Frame(frame, bg=theme.mix(theme.SURFACE_HI, theme.TEXT, 0.18), height=1)
        line.pack(fill="x", padx=10, pady=4)
        item("Версии", lambda: self._set_format("filter", "versions"),
             active=self._filter == "versions")
        item("Сборки", lambda: self._set_format("filter", "builds"),
             active=self._filter == "builds")

        window.deiconify()
        window._iskra_close = window.destroy
        track_popup_at(window, button, x, y)
        self._format_window = window
        try:
            window.grab_set()
        except tk.TclError:
            pass
        window.bind("<FocusOut>", lambda _e=None: window.destroy())
        window.bind("<Escape>", lambda _e=None: window.destroy())

    def _set_format(self, kind: str, value: str, show_all: bool = False) -> None:
        if kind == "order":
            self._order = value
            if show_all:
                self._filter = "all"
        else:
            self._filter = value
        self._fill_rows()

    def _apply_search_format(self) -> None:
        entry = getattr(self, "_search_entry", None)
        if entry is not None and getattr(entry, "_placeholder_on", False):
            self._query = ""
        else:
            self._query = self._search_var.get().strip().lower()
        self._fill_rows()

    def _on_query(self) -> None:
        entry = getattr(self, "_search_entry", None)
        if entry is not None and getattr(entry, "_placeholder_on", False):
            self._query = ""
        else:
            self._query = self._search_var.get().strip().lower()
        self._fill_rows()

    def _visible_values(self) -> list[str]:
        groups: list[tuple[str, list[str]]] = []
        caption = ""
        items: list[str] = []
        for value in self._values:
            if self._is_separator(value):
                if items:
                    groups.append((caption, items))
                caption = value[len("__sep__"):]
                items = []
                continue
            items.append(value)
        if items:
            groups.append((caption, items))

        def is_versions(name: str) -> bool:
            return "верси" in name.lower()

        builds = [g for g in groups if not is_versions(g[0])]
        versions = [g for g in groups if is_versions(g[0])]
        ordered = versions + builds if self._order == "versions" else builds + versions

        if self._filter == "builds":
            ordered = [g for g in ordered if not is_versions(g[0])]
        elif self._filter == "versions":
            ordered = [g for g in ordered if is_versions(g[0])]

        result: list[str] = []
        for name, rows in ordered:
            matched = [row for row in rows if not self._query or self._query in row.lower()]
            if not matched:
                continue
            if name:
                result.append(f"__sep__{name}")
            result.extend(matched)
        return result

    def _fill_rows(self) -> None:
        body = self._body
        if body is None or not body.winfo_exists():
            return
        for child in body.winfo_children():
            child.destroy()
        current = self.var.get()
        visible = self._visible_values()
        if not visible or all(self._is_separator(v) for v in visible):
            tk.Label(body, text="Ничего не найдено", bg=theme.SURFACE_HI, fg=theme.DIM,
                     font=theme.font(9), padx=12, pady=12).pack(fill="x")
            return
        for value in visible:
            if self._is_separator(value):
                caption = value[len("__sep__"):]
                row = tk.Frame(body, bg=theme.SURFACE_HI)
                row.pack(fill="x")
                if caption:
                    tk.Label(row, text=caption, bg=theme.SURFACE_HI, fg=theme.DIM,
                             anchor="w", font=theme.font(8), padx=12, pady=2).pack(
                                 fill="x", pady=(8, 2))
                line = tk.Frame(row, bg=theme.mix(theme.SURFACE_HI, theme.TEXT, 0.18), height=1)
                line.pack(fill="x", padx=12, pady=(2, 6))
                continue
            selected = value == current
            row_bg = theme.SURFACE_PRESS if selected else theme.SURFACE_HI
            row = tk.Frame(body, bg=row_bg, cursor="hand2")
            row.pack(fill="x")
            label = tk.Label(row, text=value, bg=row_bg,
                             fg=theme.ACCENT if selected else theme.TEXT,
                             anchor="w", font=theme.font(10, "bold" if selected else "normal"),
                             padx=12, pady=6)
            label.pack(fill="x")
            for widget in (row, label):
                widget.bind("<Button-1>", lambda _e=None, v=value: self._choose(v))
            if not selected:
                row.bind("<Enter>", lambda _e=None, r=row, l=label: self._hover_row(r, l, True))
                row.bind("<Leave>", lambda _e=None, r=row, l=label: self._hover_row(r, l, False))
                label.bind("<Enter>", lambda _e=None, r=row, l=label: self._hover_row(r, l, True))
                label.bind("<Leave>", lambda _e=None, r=row, l=label: self._hover_row(r, l, False))

    @staticmethod
    def _hover_row(row: tk.Frame, label: tk.Label, entering: bool) -> None:
        color = theme.SURFACE_PRESS if entering else theme.SURFACE_HI
        row.configure(bg=color)
        label.configure(bg=color)

    def _reveal(self, window: tk.Toplevel, width: int, height: int,
                x: int, y: int, step: int = 0) -> None:
        """Плавное раскрытие списка сверху вниз (без -alpha: он ломает отрисовку)."""
        if not window.winfo_exists():
            return
        steps = 5
        if step > steps:
            window.geometry(f"{width}x{height}+{x}+{y}")
            return
        current = max(1, int(height * step / steps))
        window.geometry(f"{width}x{current}+{x}+{y}")
        window.after(14, lambda: self._reveal(window, width, height, x, y, step + 1))

    def _outside_click(self, event) -> None:
        popup = self._popup
        if popup is None:
            return
        if 0 <= event.x <= popup.winfo_width() and 0 <= event.y <= popup.winfo_height():
            return
        self._close()

    def _choose(self, value: str) -> None:
        if self._is_separator(value):
            return
        self.var.set(value)
        self._close()
        if self._on_change is not None:
            try:
                self._on_change(None)
            except Exception:  # noqa: BLE001
                pass

    def _close(self) -> None:
        popup, self._popup = self._popup, None
        if popup is not None:
            try:
                popup.grab_release()
            except tk.TclError:
                pass
            try:
                popup.destroy()
            except tk.TclError:
                pass

    def destroy(self) -> None:
        self._close()
        super().destroy()


class VirtualList(tk.Frame):
    """Виртуальный список на одном канвасе.

    Рисуются только видимые строки, поэтому быстрая прокрутка не «догоняет»
    сотни виджетов и строки не наезжают друг на друга.
    """

    def __init__(self, master, row_height: int = 34, bg: str = theme.SURFACE,
                 on_select=None, on_install=None, install_zone: int = 44) -> None:
        super().__init__(master, bg=bg)
        self.row_height = row_height
        self._bg = bg
        self._count = 0
        self._painter = None
        self._selected = -1
        self._hover = -1
        self._on_select = on_select
        self._on_install = on_install
        self._install_zone = install_zone
        self._width = 1
        self._offset = 0.0
        self._target = 0.0
        self._animating = False

        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = SlimScrollbar(self, command=self._on_scrollbar, bg=bg)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y", padx=(4, 0))
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda _e=None: self._set_hover(-1))
        self.canvas.bind("<Button-1>", self._on_click)

    # --- данные ------------------------------------------------------------
    def set_rows(self, count: int, painter=None) -> None:
        self._count = max(0, int(count))
        if painter is not None:
            self._painter = painter
        self._hover = -1
        self._offset = min(self._offset, self._max_offset())
        self._target = self._offset
        self._redraw()

    def set_selected(self, index: int) -> None:
        self._selected = int(index)
        self._redraw()

    def set_painter(self, painter) -> None:
        self._painter = painter
        self._redraw()

    # --- прокрутка ---------------------------------------------------------
    def _max_offset(self) -> float:
        visible = max(1, self.canvas.winfo_height())
        return max(0.0, self._count * self.row_height - visible)

    def scroll(self, delta: float) -> None:
        step = (delta / 120.0) * self.row_height * 2.2
        self._target = max(0.0, min(self._max_offset(), self._target - step))
        if not self._animating:
            self._animating = True
            self._tick()

    def _tick(self) -> None:
        if not self.winfo_exists():
            return
        diff = self._target - self._offset
        if abs(diff) < 0.4:
            self._offset = self._target
            self._redraw()
            self._animating = False
            return
        self._offset += diff * 0.62
        self._redraw()
        self.after(16, self._tick)

    def ensure_visible(self, index: int, animate: bool = True) -> None:
        if index < 0:
            return
        visible = max(1, self.canvas.winfo_height())
        top = index * self.row_height
        bottom = top + self.row_height
        if top < self._offset:
            target = top
        elif bottom > self._offset + visible:
            target = bottom - visible
        else:
            return
        self._target = max(0.0, min(self._max_offset(), target))
        if abs(self._target - self._offset) > visible * 2:
            # далеко — не «доезжаем» анимацией, а сразу переходим
            self._offset = self._target
            self._animating = False
            self._redraw()
            return
        if animate:
            if not self._animating:
                self._animating = True
                self._tick()
        else:
            self._offset = self._target
            self._redraw()

    def to_top(self) -> None:
        self._animating = False
        self._offset = 0.0
        self._target = 0.0
        self._redraw()

    def _on_scrollbar(self, *args) -> None:
        if not args:
            return
        if args[0] == "moveto":
            fraction = float(args[1])
            self._offset = fraction * self._max_offset()
        elif args[0] == "scroll":
            amount = int(args[1])
            if args[2] == "units":
                self._offset += amount * self.row_height
            else:
                self._offset += amount * max(1, self.canvas.winfo_height())
        self._offset = max(0.0, min(self._max_offset(), self._offset))
        self._target = self._offset
        self._animating = False
        self._redraw()

    def _on_wheel(self, event) -> None:
        self.scroll(event.delta)

    # --- события -----------------------------------------------------------
    def _on_configure(self, event) -> None:
        self._width = max(1, event.width)
        self._offset = min(self._offset, self._max_offset())
        self._target = min(self._target, self._max_offset())
        self._redraw()

    def _index_at(self, y: int) -> int:
        index = int((self._offset + y) // self.row_height)
        return index if 0 <= index < self._count else -1

    def _on_motion(self, event) -> None:
        self._set_hover(self._index_at(event.y))

    def _set_hover(self, index: int) -> None:
        if index == self._hover:
            return
        self._hover = index
        self._redraw()

    def _on_click(self, event) -> None:
        index = self._index_at(event.y)
        if index < 0:
            return
        if self._on_install is not None and event.x >= self._width - self._install_zone:
            self._on_install(index)
            return
        if self._on_select is not None:
            self._on_select(index)

    # --- отрисовка ---------------------------------------------------------
    def _redraw(self) -> None:
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        height = max(1, self.canvas.winfo_height())
        if self._painter is None or self._count == 0:
            self._update_scrollbar()
            return
        first = max(0, int(self._offset // self.row_height) - 1)
        visible = int(height // self.row_height) + 3
        last = min(self._count, first + visible)
        for index in range(first, last):
            y = index * self.row_height - self._offset
            self._painter(self.canvas, index, y, self._width, self.row_height,
                          index == self._selected, index == self._hover)
        self._update_scrollbar()

    def _update_scrollbar(self) -> None:
        height = max(1, self.canvas.winfo_height())
        total = max(1, self._count * self.row_height)
        if total <= height:
            self.scrollbar.set(0.0, 1.0)
        else:
            self.scrollbar.set(self._offset / total, min(1.0, (self._offset + height) / total))


def attach_hover(root_widget, members, normal: str, hover: str, delay: int = 22) -> None:
    """Плавная подсветка строки без мерцания при переходе между вложенными виджетами."""
    state = {"job": None, "active": False}

    def apply(color: str) -> None:
        for widget in members:
            try:
                widget.configure(bg=color)
            except tk.TclError:
                pass

    def finish() -> None:
        state["job"] = None
        state["active"] = False
        apply(normal)

    def enter(_event=None):
        if state["job"] is not None:
            try:
                root_widget.after_cancel(state["job"])
            except Exception:  # noqa: BLE001
                pass
            state["job"] = None
        if not state["active"]:
            state["active"] = True
            apply(hover)

    def leave(_event=None):
        if state["job"] is None:
            state["job"] = root_widget.after(delay, finish)

    for widget in members:
        widget.bind("<Enter>", enter, add="+")
        widget.bind("<Leave>", leave, add="+")


class Label(tk.Label):
    def __init__(self, master, text: str = "", size: int = 10, color: str | None = None,
                 weight: str = "normal", **kwargs) -> None:
        kwargs.setdefault("bg", master.cget("bg"))
        super().__init__(master, text=text, fg=color or theme.TEXT,
                         font=theme.font(size, weight), **kwargs)


class Spinner(tk.Canvas):
    def __init__(self, master, size: int = 18, color: str = theme.ACCENT) -> None:
        super().__init__(master, width=size, height=size, bg=master.cget("bg"),
                         highlightthickness=0, bd=0)
        self._size = size
        self._color = color
        self._angle = 0
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._tick()

    def stop(self) -> None:
        self._running = False
        self.delete("all")

    def _tick(self) -> None:
        if not self._running or not self.winfo_exists():
            return
        self._angle = (self._angle + 30) % 360
        self.delete("all")
        pad = 2
        self.create_arc(pad, pad, self._size - pad, self._size - pad,
                        start=self._angle, extent=270, style="arc",
                        outline=self._color, width=2)
        self.after(70, self._tick)


class Checkbox(tk.Frame):
    """Галочка в стиле лаунчера вместо системного ttk.Checkbutton с крестом."""

    def __init__(self, master, text: str = "", variable=None, command=None,
                 bg: str | None = None, size: int = 20, font_size: int = 10) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, bg=self._bg, cursor="hand2")
        self.var = variable if variable is not None else tk.BooleanVar()
        self._command = command
        self._size = size
        self._hover = False
        self.canvas = tk.Canvas(self, width=size, height=size, bg=self._bg,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack(side="left")
        self.label = tk.Label(self, text=text, bg=self._bg, fg=theme.TEXT,
                              font=theme.font(font_size), anchor="w", cursor="hand2")
        self.label.pack(side="left", padx=(9, 0))
        for widget in (self, self.canvas, self.label):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", lambda _e=None: self._set_hover(True))
            widget.bind("<Leave>", lambda _e=None: self._set_hover(False))
        self.var.trace_add("write", lambda *_a: self._draw())
        self._draw()

    def _set_hover(self, value: bool) -> None:
        if self._hover != value:
            self._hover = value
            self._draw()

    def _draw(self) -> None:
        if not self.canvas.winfo_exists():
            return
        self.canvas.delete("all")
        size = self._size
        checked = bool(self.var.get())
        outer = theme.ACCENT if checked else theme.BORDER
        inner = theme.ACCENT if checked else (theme.SURFACE_PRESS if self._hover else theme.SURFACE_HI)
        self.canvas.create_image(0, 0, anchor="nw", image=rounded_photo(size, size, 5, outer, self._bg))
        if not checked:
            self.canvas.create_image(1, 1, anchor="nw",
                                     image=rounded_photo(size - 2, size - 2, 4, inner, outer))
        else:
            self.canvas.create_line(size * 0.24, size * 0.52, size * 0.43, size * 0.72,
                                    size * 0.78, size * 0.28, fill=theme.ACCENT_TEXT, width=3,
                                    capstyle="round", joinstyle="round")

    def _on_click(self, _event=None) -> None:
        self.var.set(not bool(self.var.get()))
        if self._command is not None:
            self._command()

    def get(self) -> bool:
        return bool(self.var.get())

    def set(self, value: bool) -> None:
        self.var.set(bool(value))


