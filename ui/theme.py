"""Оформление: схема (тёмная/светлая), акцентный цвет, цвет текста, палитра."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# --- предустановки акцента -------------------------------------------------
ACCENTS = {
    "spark": "#ff7a45",
    "ember": "#ff4d5e",
    "gold": "#ffc93c",
    "violet": "#a78bfa",
}
ACCENT_TITLES = {
    "spark": "Оранжевый (искра)",
    "ember": "Красный",
    "gold": "Жёлтый",
    "violet": "Фиолетовый",
}

# --- значения по умолчанию (тёмная схема) ----------------------------------
BG = "#0e1016"
SIDEBAR = "#12141c"
SURFACE = "#171a23"
SURFACE_HI = "#1e2230"
SURFACE_PRESS = "#262c3d"
BORDER = "#262b3a"
TEXT = "#e8ebf5"
MUTED = "#8b93a8"
DIM = "#5f6779"
ACCENT = "#ff7a45"
ACCENT_HOVER = "#ff9166"
ACCENT_PRESS = "#e0642f"
ACCENT_TEXT = "#1b0f08"
GREEN = "#48d18a"
YELLOW = "#ffcc66"
RED = "#ff5d6c"
BLUE = "#63a9ff"
VIOLET = "#a78bfa"
SCHEME = "dark"

_FAMILY: str | None = None
_MONO: str | None = None


# --- цветовые утилиты -------------------------------------------------------
def _rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _hex(red: float, green: float, blue: float) -> str:
    return "#%02x%02x%02x" % (
        max(0, min(255, round(red))),
        max(0, min(255, round(green))),
        max(0, min(255, round(blue))),
    )


def mix(color_a: str, color_b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ra, ga, ba = _rgb(color_a)
    rb, gb, bb = _rgb(color_b)
    return _hex(ra + (rb - ra) * t, ga + (gb - ga) * t, ba + (bb - ba) * t)


def shade(color: str, amount: float) -> str:
    """amount > 0 — светлее, < 0 — темнее."""
    target = "#ffffff" if amount >= 0 else "#000000"
    return mix(color, target, abs(amount))


def luminance(color: str) -> float:
    red, green, blue = _rgb(color)
    return (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255.0


def contrast_text(color: str) -> str:
    return "#14171f" if luminance(color) > 0.62 else "#ffffff"


def build(scheme: str = "dark", accent: str = ACCENTS["spark"], text: str | None = None) -> dict:
    accent = accent if isinstance(accent, str) and accent.startswith("#") else ACCENTS["spark"]
    if scheme == "light":
        bg = "#eef0f6"
        sidebar = "#ffffff"
        surface = "#ffffff"
        surface_hi = "#f2f4f9"
        press = "#e7eaf2"
        border = "#d7dce7"
        base_text = text or "#171a22"
        return {
            "SCHEME": "light",
            "BG": bg,
            "SIDEBAR": sidebar,
            "SURFACE": surface,
            "SURFACE_HI": surface_hi,
            "SURFACE_PRESS": press,
            "BORDER": border,
            "TEXT": base_text,
            "MUTED": mix(base_text, bg, 0.42),
            "DIM": mix(base_text, bg, 0.58),
            "ACCENT": accent,
            "ACCENT_HOVER": shade(accent, -0.10),
            "ACCENT_PRESS": shade(accent, -0.22),
            "ACCENT_TEXT": contrast_text(accent),
            "GREEN": "#1f9d63",
            "YELLOW": "#c88900",
            "RED": "#d9455a",
            "BLUE": "#3a7bd5",
            "VIOLET": "#7c5cf0",
        }
    bg = "#0e1016"
    sidebar = "#12141c"
    surface = "#171a23"
    base_text = text or "#e8ebf5"
    return {
        "SCHEME": "dark",
        "BG": bg,
        "SIDEBAR": sidebar,
        "SURFACE": surface,
        "SURFACE_HI": shade(surface, 0.06),
        "SURFACE_PRESS": shade(surface, 0.12),
        "BORDER": "#262b3a",
        "TEXT": base_text,
        "MUTED": mix(base_text, bg, 0.55),
        "DIM": mix(base_text, bg, 0.68),
        "ACCENT": accent,
        "ACCENT_HOVER": shade(accent, 0.18),
        "ACCENT_PRESS": shade(accent, -0.14),
        "ACCENT_TEXT": contrast_text(accent),
        "GREEN": "#48d18a",
        "YELLOW": "#ffcc66",
        "RED": "#ff5d6c",
        "BLUE": "#63a9ff",
        "VIOLET": "#a78bfa",
    }


def apply_config(cfg: dict | None) -> None:
    """Применяет настройки оформления к палитре модуля."""
    cfg = cfg or {}
    scheme = str(cfg.get("scheme") or "dark")
    accent_key = str(cfg.get("accent") or "spark")
    if accent_key == "custom":
        accent = str(cfg.get("accent_custom") or ACCENTS["spark"])
    else:
        accent = ACCENTS.get(accent_key, ACCENTS["spark"])

    text = None  # цвет текста всегда подстраивается под схему

    globals().update(build(scheme, accent, text))


# --- шрифты ----------------------------------------------------------------
def ui_family() -> str:
    global _FAMILY
    if _FAMILY is None:
        try:
            families = set(tkfont.families())
        except tk.TclError:
            families = set()
        for name in ("Segoe UI Variable Text", "Segoe UI", "Inter", "Tahoma", "Verdana"):
            if name in families:
                _FAMILY = name
                break
        else:
            _FAMILY = "TkDefaultFont"
    return _FAMILY


def mono_family() -> str:
    global _MONO
    if _MONO is None:
        try:
            families = set(tkfont.families())
        except tk.TclError:
            families = set()
        for name in ("Cascadia Mono", "Consolas", "JetBrains Mono", "Courier New"):
            if name in families:
                _MONO = name
                break
        else:
            _MONO = "TkFixedFont"
    return _MONO


def font(size: int = 10, weight: str = "normal") -> tuple:
    return (ui_family(), size, weight)


def mono(size: int = 9) -> tuple:
    return (mono_family(), size)


def setup(root: tk.Misc) -> None:
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.background", SURFACE_HI)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", ACCENT_TEXT)
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    root.option_add("*TCombobox*Listbox.font", font(10))
    root.option_add("*Font", font(10))

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TCombobox",
                    fieldbackground=SURFACE_HI, background=SURFACE_HI,
                    foreground=TEXT, arrowcolor=MUTED, bordercolor=BORDER,
                    lightcolor=SURFACE_HI, darkcolor=SURFACE_HI,
                    padding=6, relief="flat", borderwidth=0)
    style.map("TCombobox",
              fieldbackground=[("readonly", SURFACE_HI), ("disabled", SURFACE)],
              foreground=[("disabled", DIM)],
              arrowcolor=[("active", ACCENT)])
    style.configure("Vertical.TScrollbar",
                    background=BORDER, troughcolor=SURFACE, bordercolor=SURFACE,
                    arrowcolor=MUTED, width=8, borderwidth=0, relief="flat")
    style.map("Vertical.TScrollbar", background=[("active", SURFACE_PRESS)])
    style.configure("TCheckbutton", background=SURFACE, foreground=TEXT,
                    focuscolor=SURFACE, font=font(10))
    style.map("TCheckbutton", background=[("active", SURFACE)],
              foreground=[("active", TEXT)])


def is_dark(color: str | None = None) -> bool:
    """Тёмная ли схема: по яркости фона."""
    value = (color or BG or "#101218").lstrip("#")
    try:
        r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except ValueError:
        return True
    return (r * 299 + g * 587 + b * 114) / 1000 < 128
