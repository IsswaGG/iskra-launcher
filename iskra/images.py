"""Подготовка фоновой картинки средствами Windows (без внешних зависимостей)."""

from __future__ import annotations

import base64
import hashlib
import subprocess
import sys
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000

_SCRIPT = r"""
Add-Type -AssemblyName System.Drawing
$src = [System.Drawing.Image]::FromFile('{source}')
$width = {width}
$height = {height}
$bmp = New-Object System.Drawing.Bitmap($width, $height)
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
$graphics.Clear([System.Drawing.ColorTranslator]::FromHtml('{base}'))
$scale = [Math]::Max($width / $src.Width, $height / $src.Height)
$drawWidth = [int]($src.Width * $scale)
$drawHeight = [int]($src.Height * $scale)
$left = [int](($width - $drawWidth) / 2)
$top = [int](($height - $drawHeight) / 2)
$matrix = New-Object System.Drawing.Imaging.ColorMatrix
$matrix.Matrix33 = {alpha}
$attributes = New-Object System.Drawing.Imaging.ImageAttributes
$attributes.SetColorMatrix($matrix)
$rect = New-Object System.Drawing.Rectangle($left, $top, $drawWidth, $drawHeight)
$graphics.DrawImage($src, $rect, 0, 0, $src.Width, $src.Height, [System.Drawing.GraphicsUnit]::Pixel, $attributes)
$graphics.Dispose()
$bmp.Save('{dest}', [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
$src.Dispose()
"""


def cache_key(source: Path, width: int, height: int, opacity: int, base: str) -> str:
    try:
        stat = source.stat()
        stamp = f"{stat.st_mtime_ns}:{stat.st_size}"
    except OSError:
        stamp = "0"
    raw = f"{source}|{stamp}|{width}x{height}|{opacity}|{base}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def make_background(*args, **kwargs):
    """Фон пересобирается только в Windows (PowerShell); в Linux — без обработки."""
    if not sys.platform.startswith("win"):
        return None
    return _make_background(*args, **kwargs)


def _make_background(source, dest, width: int, height: int, opacity: int = 100,
                    base: str = "#000000") -> Path | None:
    """Готовит PNG нужного размера: картинка по центру с обрезкой + затемнение."""
    source = Path(source)
    dest = Path(dest)
    if not source.is_file() or width <= 0 or height <= 0:
        return None
    if dest.is_file() and dest.stat().st_size > 0:
        return dest

    alpha = max(0.0, min(1.0, opacity / 100.0))
    script = _SCRIPT.format(source=str(source).replace("'", "''"),
                            dest=str(dest).replace("'", "''"),
                            width=int(width), height=int(height),
                            base=base, alpha=f"{alpha:.3f}")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", encoded],
            capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    return None
