"""Падающий снег поверх окна лаунчера: мягкие полупрозрачные точки, клики сквозь слой."""

from __future__ import annotations

import math
import random
import sys
import tkinter as tk

from ui import theme

KEY = "#010203"
SIZES = (5, 7, 9, 12)


class SnowOverlay:
    def __init__(self, app, density: float = 1.0) -> None:
        self.app = app
        self.density = density
        self.window = tk.Toplevel(app)
        self.window.overrideredirect(True)
        self.window.configure(bg=KEY)
        try:
            self.window.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        try:
            # полупрозрачность всего слоя: точки остаются светлыми, но просвечивают фон
            self.window.attributes("-alpha", 0.55)
        except tk.TclError:
            pass
        try:
            self.window.transient(app)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.window, bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self._sprites: dict = {}
        self._after = None
        self._last = None
        self._frame = 0
        self._flakes: list[dict] = []
        self._width = 1
        self._height = 1
        self._blocked: list[tuple[int, int, int, int]] = []
        self._blocked_time = 0.0
        self._bind()
        self.window.update_idletasks()
        self._make_clickthrough()
        self.reposition()
        self.lift()
        self._tick()

    # --- WinAPI: клики сквозь слой ------------------------------------------
    def _make_clickthrough(self) -> None:
        """Только WS_EX_TRANSPARENT: Tk сам управляет прозрачным цветом,
        а WS_EX_LAYERED/NOACTIVATE ломают отрисовку такого окна."""
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
            child = self.window.winfo_id()
            hwnds = [child]
            parent = user32.GetParent(child)
            while parent:
                hwnds.append(parent)
                parent = user32.GetParent(parent)
            for hwnd in hwnds:
                style = user32.GetWindowLongW(hwnd, -20)
                style |= 0x20
                user32.SetWindowLongW(hwnd, -20, style)
            # владелец — окно лаунчера: снег не отстаёт и не пропадает при смене вкладок
            try:
                app_child = self.app.winfo_id()
                app_hwnd = user32.GetParent(app_child) or app_child
                user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                                     ctypes.c_void_p]
                user32.SetWindowLongPtrW(hwnds[-1], -8, ctypes.c_void_p(app_hwnd))
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass

    def style_done(self) -> None:
        self.window.update_idletasks()
        self._make_clickthrough()

    # --- привязки ------------------------------------------------------------
    def _bind(self) -> None:
        app = self.app
        app.bind("<Configure>", lambda _e: self.reposition(), add="+")
        app.bind("<FocusIn>", lambda _e: self.lift(), add="+")
        app.bind("<Button-1>", lambda _e: self.after_lift(), add="+")
        app.bind("<Unmap>", lambda _e: self._hide(), add="+")
        app.bind("<Map>", lambda _e: self._show(), add="+")
        self.window.bind("<Map>", lambda _e: self.after_styles(), add="+")
        app.bind("<Destroy>", lambda _e: self.destroy() if _e.widget is app else None, add="+")

    def after_lift(self) -> None:
        try:
            self.window.after(15, self.lift)
        except tk.TclError:
            pass

    def after_styles(self) -> None:
        try:
            self.window.after(30, self.style_done)
        except tk.TclError:
            pass

    def _keep_above(self) -> None:
        """Пока лаунчер на переднем плане — держим снег прямо над ним."""
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            child = self.app.winfo_id()
            app_hwnd = user32.GetParent(child) or child
            if user32.GetForegroundWindow() == app_hwnd and self.window.winfo_exists():
                self.window.lift()
        except Exception:  # noqa: BLE001
            pass

    def lift(self) -> None:
        """Поднимаем только над окном лаунчера (owned window), без topmost —
        когда сверху другое приложение, снег скрывается вместе с лаунчером."""
        try:
            if self.window.winfo_exists() and self.app.state() == "normal":
                self.window.deiconify()
                self.window.lift()
        except tk.TclError:
            pass

    def _hide(self) -> None:
        try:
            self.window.withdraw()
        except tk.TclError:
            pass

    def _show(self) -> None:
        try:
            if self.app.state() == "normal":
                self.window.deiconify()
                self.window.lift()
        except tk.TclError:
            pass

    def reposition(self) -> None:
        try:
            if not self.window.winfo_exists():
                return
            if self.app.state() != "normal":
                return
            width = self.app.winfo_width()
            height = self.app.winfo_height()
            x = self.app.winfo_rootx()
            y = self.app.winfo_rooty()
            self.window.geometry(f"{width}x{height}+{x}+{y}")
            if width != self._width or height != self._height:
                self._width, self._height = width, height
                self._seed()
        except tk.TclError:
            pass

    # --- снежинки ------------------------------------------------------------
    def _sprite(self, tint: str, size: int):
        key = (tint, size)
        photo = self._sprites.get(key)
        if photo is not None:
            return photo
        scheme = "light" if getattr(theme, "SCHEME", "dark") == "light" else "dark"
        try:
            from iskra.paths import assets_dir

            path = assets_dir() / "snow" / "dots" / f"{scheme}_{tint}_{size}.png"
            if path.is_file():
                photo = tk.PhotoImage(file=str(path))
                self._sprites[key] = photo
                return photo
        except Exception:  # noqa: BLE001
            pass
        return None

    def _seed(self) -> None:
        count = max(18, int(self._width * self._height / 16000 * self.density))
        rnd = random.Random(42)
        self._flakes = []
        for _ in range(count):
            depth = rnd.random()
            if depth < 0.35:
                tint, size = "d", 7
            elif depth < 0.65:
                tint, size = "m", 9
            elif depth < 0.88:
                tint, size = "m", 7
            else:
                tint, size = "b", 12
            self._flakes.append({
                "x": rnd.uniform(0, max(1, self._width)),
                "y": rnd.uniform(0, max(1, self._height)),
                "tint": tint,
                "size": size,
                "speed": 10 + depth * 26 + rnd.uniform(0, 8),
                "sway": rnd.uniform(6, 22),
                "phase": rnd.uniform(0, math.tau),
                "rate": rnd.uniform(0.35, 1.05),
                "depth": depth,
            })

    def _draw(self) -> None:
        self.canvas.delete("all")
        w, h = self._width, self._height
        if w <= 2 or h <= 2:
            return
        for flake in self._flakes:
            sprite = self._sprite(flake["tint"], flake["size"])
            if sprite is not None:
                self.canvas.create_image(flake["x"], flake["y"], image=sprite)
            else:
                r = flake["size"] / 2
                self.canvas.create_oval(flake["x"] - r, flake["y"] - r,
                                        flake["x"] + r, flake["y"] + r,
                                        fill="#b8c1d3", outline="")

    def _tick(self) -> None:
        if not self.window.winfo_exists():
            return
        import time

        now = time.monotonic()
        if self._last is None:
            self._last = now
        dt = min(0.06, max(0.001, now - self._last))
        self._last = now
        if self.app.state() != "normal":
            self._after = self.window.after(120, self._tick)
            return
        for flake in self._flakes:
            flake["y"] += flake["speed"] * dt
            flake["phase"] += flake["rate"] * dt
            flake["x"] += math.sin(flake["phase"]) * flake["sway"] * dt
            if flake["y"] > self._height + 14:
                flake["y"] = -14
                flake["x"] = random.uniform(0, max(1, self._width))
            if flake["x"] < -14:
                flake["x"] = self._width + 14
            elif flake["x"] > self._width + 14:
                flake["x"] = -14
        self._frame += 1
        if self._frame % 9 == 0:
            self._keep_above()
        self._draw()
        self._after = self.window.after(33, self._tick)

    def destroy(self) -> None:
        try:
            if self._after is not None:
                self.window.after_cancel(self._after)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.window.destroy()
        except tk.TclError:
            pass
