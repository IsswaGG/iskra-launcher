"""Иконка лаунчера в цвете темы и тёмный заголовок окна."""

from __future__ import annotations

import base64
import ctypes
import hashlib
import struct
import subprocess
import sys
import pathlib
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
from .paths import LAUNCHER_ROOT, assets_dir

ROOT = LAUNCHER_ROOT
SPARK_COLOR = "#ff7a45"
ASSETS = assets_dir()

_TEMPLATE = r"""
Add-Type -AssemblyName System.Drawing
$size = __SIZE__
$bmp = New-Object System.Drawing.Bitmap($size, $size)
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.Clear([System.Drawing.Color]::Transparent)
$cx = $size / 2.0
$cy = $size / 2.0

$outer = New-Object 'System.Drawing.PointF[]' 8
$inner = New-Object 'System.Drawing.PointF[]' 8
for ($i = 0; $i -lt 8; $i++) {
    $angle = [Math]::PI / 4.0 * $i - [Math]::PI / 2.0
    if ($i % 2 -eq 0) { $radius = $size * 0.375 } else { $radius = $size * 0.100 }
    $outer[$i] = New-Object System.Drawing.PointF([float]($cx + $radius * [Math]::Cos($angle)),
                                                  [float]($cy + $radius * [Math]::Sin($angle)))
}
for ($i = 0; $i -lt 8; $i++) {
    $angle = [Math]::PI / 4.0 * $i - [Math]::PI / 2.0
    if ($i % 2 -eq 0) { $radius = $size * 0.172 } else { $radius = $size * 0.055 }
    $inner[$i] = New-Object System.Drawing.PointF([float]($cx + $radius * [Math]::Cos($angle)),
                                                  [float]($cy + $radius * [Math]::Sin($angle)))
}

$brush = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml('__COLOR__'))
$graphics.FillPolygon($brush, $outer)
$light = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml('__LIGHT__'))
$graphics.FillPolygon($light, $inner)
$graphics.Dispose()
$bmp.Save('__DEST__', [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"""


def _light(color: str) -> str:
    value = color.lstrip("#")
    red, green, blue = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    def mix(channel: int) -> int:
        return round(channel + (255 - channel) * 0.55)
    return "#%02x%02x%02x" % (mix(red), mix(green), mix(blue))


def _png_bytes(color: str, size: int, dest: Path) -> bytes | None:
    script = (_TEMPLATE.replace("__SIZE__", str(int(size)))
              .replace("__COLOR__", color)
              .replace("__LIGHT__", _light(color))
              .replace("__DEST__", str(dest).replace("'", "''")))
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-EncodedCommand", encoded],
                       capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if dest.is_file() and dest.stat().st_size > 0:
        return dest.read_bytes()
    return None


def build_icon(color: str, target: Path) -> Path | None:
    """ICO с прозрачным фоном: только искра в цвете темы."""
    target = Path(target)
    key = hashlib.sha1((color + "|v2").encode("utf-8")).hexdigest()[:8]
    cache = ROOT / "data" / "icons"
    cache.mkdir(parents=True, exist_ok=True)
    png = cache / f"iskra-{key}.png"
    data = png.read_bytes() if png.is_file() else _png_bytes(color, 256, png)
    if not data:
        return None

    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(data), 6 + 16)
    try:
        target.write_bytes(header + entry + data)
    except OSError:
        return None
    return target


_RESIZE_TEMPLATE = r"""
Add-Type -AssemblyName System.Drawing
\ = [System.Drawing.Image]::FromFile('__SRC__')
foreach (\ in 16, 24, 32, 48, 64, 128, 256) {
    \ = New-Object System.Drawing.Bitmap(\, \)
    \ = [System.Drawing.Graphics]::FromImage(\)
    \.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    \.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    \.Clear([System.Drawing.Color]::Transparent)
    \.DrawImage(\, 0, 0, \, \)
    \.Dispose()
    \.Save("__DIR__\\iskra-\.png", [System.Drawing.Imaging.ImageFormat]::Png)
    \.Dispose()
}
\.Dispose()
"""


_RESIZE_TEMPLATE = r"""
Add-Type -AssemblyName System.Drawing
$src = [System.Drawing.Image]::FromFile('__SRC__')
foreach ($size in 16, 24, 32, 48, 64, 128, 256) {
    $bmp = New-Object System.Drawing.Bitmap($size, $size)
    $graphics = [System.Drawing.Graphics]::FromImage($bmp)
    $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $graphics.Clear([System.Drawing.Color]::Transparent)
    $graphics.DrawImage($src, 0, 0, $size, $size)
    $graphics.Dispose()
    $bmp.Save("__DIR__\iskra-$size.png", [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}
$src.Dispose()
"""

_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _brand_frames() -> pathlib.Path | None:
    frames_dir = ROOT / "data" / "icons" / "brand"
    frames_dir.mkdir(parents=True, exist_ok=True)
    if all((frames_dir / f"iskra-{size}.png").is_file() for size in _SIZES):
        return frames_dir
    source = ASSETS / "iskra.png"
    if not source.is_file():
        return None
    script = (_RESIZE_TEMPLATE.replace("__SRC__", str(source).replace("'", "''"))
              .replace("__DIR__", str(frames_dir).replace("'", "''")))
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                       capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return None
    if not all((frames_dir / f"iskra-{size}.png").is_file() for size in _SIZES):
        return None
    return frames_dir


def build_brand_icon(target: Path) -> Path | None:
    """Иконка приложения из assets/iskra.png во всех размерах."""
    target = Path(target)
    frames_dir = _brand_frames()
    if frames_dir is None:
        return build_icon(SPARK_COLOR, target)

    entries = []
    payload = b""
    offset = 6 + 16 * len(_SIZES)
    for size in _SIZES:
        data = (frames_dir / f"iskra-{size}.png").read_bytes()
        side = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
        payload += data
    header = struct.pack("<HHH", 0, 1, len(_SIZES))
    try:
        target.write_bytes(header + b"".join(entries) + payload)
    except OSError:
        return None
    return target


def set_window_icon(window, color: str, season: str | None = None) -> None:
    if season:
        from . import seasons

        ico = seasons.ico_path(season)
        png = seasons.png_path(season)
        try:
            if sys.platform.startswith("win") and ico.is_file():
                window.iconbitmap(default=str(ico))
                return
            if png.is_file():
                import tkinter as tk

                photo = tk.PhotoImage(file=str(png))
                window.iconphoto(True, photo)
                window._iskra_icon = photo
                return
        except Exception:  # noqa: BLE001
            pass
    if not sys.platform.startswith("win"):
        # на Linux/macOS Tk не понимает .ico — берём PNG
        png = ASSETS / "iskra.png"
        if not png.is_file():
            return
        try:
            import tkinter as tk

            photo = tk.PhotoImage(file=str(png))
            window.iconphoto(True, photo)
            window._iskra_icon = photo  # держим ссылку, иначе сборщик мусора удалит
        except Exception:  # noqa: BLE001
            pass
        return

    target = ASSETS / "iskra.ico"
    built = build_brand_icon(target)
    if built is None:
        return
    try:
        window.iconbitmap(default=str(built))
    except Exception:  # noqa: BLE001
        pass
    try:
        import os

        local = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Iskra"
        local.mkdir(parents=True, exist_ok=True)
        (local / "iskra.ico").write_bytes(built.read_bytes())
    except OSError:
        pass


def _colorref(color: str) -> int:
    value = color.lstrip("#")
    red, green, blue = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return red | (green << 8) | (blue << 16)


def set_dark_titlebar(window, dark: bool, background: str = "#0e1016") -> None:
    """Тёмный/светлый заголовок и рамка окна (Windows 10/11)."""
    if not sys.platform.startswith("win"):
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
    except Exception:  # noqa: BLE001
        return
    flags = ctypes.c_int(1 if dark else 0)
    for attribute in (20, 19):
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(flags), ctypes.sizeof(flags))
        except Exception:  # noqa: BLE001
            pass
    color = ctypes.c_int(_colorref(background))
    for attribute in (35, 34):  # caption color, border color
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(color), ctypes.sizeof(color))
        except Exception:  # noqa: BLE001
            pass

_PHOTOS: dict = {}


def reset_photo_cache() -> None:
    """Сбрасывает кеш PhotoImage — после смены Tk-окна старые объекты недействительны."""
    _PHOTOS.clear()


def spark_photo(color: str, size: int = 54):
    """Готовая картинка искры в цвете темы (для логотипа в панели)."""
    import tkinter as tk

    key = (color, int(size))
    cached = _PHOTOS.get(key)
    if cached is not None:
        return cached
    if not sys.platform.startswith("win"):
        return None

    digest = hashlib.sha1((color + "|v2").encode("utf-8")).hexdigest()[:8]
    cache = ROOT / "data" / "icons"
    cache.mkdir(parents=True, exist_ok=True)
    png = cache / f"iskra-{digest}.png"
    if not png.is_file() and _png_bytes(color, 256, png) is None:
        return None
    try:
        photo = tk.PhotoImage(file=str(png))
    except tk.TclError:
        return None
    factor = max(1, round(256 / max(8, int(size))))
    if factor > 1:
        photo = photo.subsample(factor)
    _PHOTOS[key] = photo
    return photo

_GLYPH_TEMPLATE = r"""
Add-Type -AssemblyName System.Drawing
$size = __SIZE__
$bmp = New-Object System.Drawing.Bitmap($size, $size)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.Clear([System.Drawing.Color]::Transparent)
$brush = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml('__COLOR__'))
$pen = New-Object System.Drawing.Pen([System.Drawing.ColorTranslator]::FromHtml('__COLOR__'), [float]($size * 0.09))
$pen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
$pen.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
$s = [float]$size
__BODY__
$g.Dispose()
$bmp.Save('__DEST__', [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"""

_GLYPH_BODY = {
    "play": """
$points = New-Object 'System.Drawing.PointF[]' 3
$points[0] = New-Object System.Drawing.PointF([float]($s * 0.28), [float]($s * 0.18))
$points[1] = New-Object System.Drawing.PointF([float]($s * 0.84), [float]($s * 0.5))
$points[2] = New-Object System.Drawing.PointF([float]($s * 0.28), [float]($s * 0.82))
$g.FillPolygon($brush, $points)
""",
    "versions": """
$g.FillRectangle($brush, [float]($s * 0.16), [float]($s * 0.20), [float]($s * 0.68), [float]($s * 0.16))
$g.FillRectangle($brush, [float]($s * 0.16), [float]($s * 0.43), [float]($s * 0.48), [float]($s * 0.16))
$g.FillRectangle($brush, [float]($s * 0.16), [float]($s * 0.66), [float]($s * 0.58), [float]($s * 0.16))
""",
    "instances": """
$g.FillRectangle($brush, [float]($s * 0.14), [float]($s * 0.14), [float]($s * 0.46), [float]($s * 0.34))
$g.FillRectangle($brush, [float]($s * 0.40), [float]($s * 0.52), [float]($s * 0.46), [float]($s * 0.34))
""",
    "settings": """
$g.DrawEllipse($pen, [float]($s * 0.18), [float]($s * 0.18), [float]($s * 0.64), [float]($s * 0.64))
$g.FillEllipse($brush, [float]($s * 0.42), [float]($s * 0.42), [float]($s * 0.16), [float]($s * 0.16))
for ($i = 0; $i -lt 8; $i++) {
    $angle = [Math]::PI / 4.0 * $i
    $x1 = $s * 0.5 + [Math]::Cos($angle) * $s * 0.38
    $y1 = $s * 0.5 + [Math]::Sin($angle) * $s * 0.38
    $x2 = $s * 0.5 + [Math]::Cos($angle) * $s * 0.48
    $y2 = $s * 0.5 + [Math]::Sin($angle) * $s * 0.48
    $g.DrawLine($pen, [float]$x1, [float]$y1, [float]$x2, [float]$y2)
}
""",
    "download": """
$g.DrawLine($pen, [float]($s * 0.5), [float]($s * 0.16), [float]($s * 0.5), [float]($s * 0.62))
$g.DrawLine($pen, [float]($s * 0.28), [float]($s * 0.42), [float]($s * 0.5), [float]($s * 0.64))
$g.DrawLine($pen, [float]($s * 0.72), [float]($s * 0.42), [float]($s * 0.5), [float]($s * 0.64))
$g.DrawLine($pen, [float]($s * 0.2), [float]($s * 0.82), [float]($s * 0.8), [float]($s * 0.82))
""",
}

_PHOTO_CACHE: dict = {}


def glyph_photo(kind: str, color: str, size: int = 18):
    """Чёткая иконка интерфейса (рисуется GDI+ и кэшируется)."""
    import tkinter as tk

    key = (kind, color, int(size))
    if key in _PHOTO_CACHE:
        return _PHOTO_CACHE[key]
    body = _GLYPH_BODY.get(kind)
    if body is None:
        return None
    base = 64
    digest = hashlib.sha1(f"{kind}|{color}|v1".encode("utf-8")).hexdigest()[:10]
    cache = ROOT / "data" / "icons"
    cache.mkdir(parents=True, exist_ok=True)
    png = cache / f"glyph-{digest}.png"
    if not png.is_file():
        script = (_GLYPH_TEMPLATE.replace("__SIZE__", str(base))
                  .replace("__COLOR__", color)
                  .replace("__BODY__", body)
                  .replace("__DEST__", str(png).replace("'", "''")))
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        try:
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                            "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                           capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
    if not png.is_file():
        return None
    try:
        photo = tk.PhotoImage(file=str(png))
    except tk.TclError:
        return None
    factor = max(1, round(base / max(6, int(size))))
    if factor > 1:
        photo = photo.subsample(factor)
    _PHOTO_CACHE[key] = photo
    return photo
