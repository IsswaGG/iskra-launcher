"""Генерация иконки лаунчера (запускается один раз при сборке)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SIZE = 256


def build() -> Path:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([6, 6, SIZE - 6, SIZE - 6], radius=58, fill=(23, 26, 35, 255))
    draw.rounded_rectangle([6, 6, SIZE - 6, SIZE - 6], radius=58, outline=(38, 43, 58, 255), width=3)

    center = SIZE / 2
    points = []
    for index in range(8):
        angle = math.pi / 4 * index - math.pi / 2
        radius = 96 if index % 2 == 0 else 26
        points.append((center + radius * math.cos(angle), center + radius * math.sin(angle)))
    draw.polygon(points, fill=(255, 122, 69, 255))

    inner = []
    for index in range(8):
        angle = math.pi / 4 * index - math.pi / 2
        radius = 44 if index % 2 == 0 else 14
        inner.append((center + radius * math.cos(angle), center + radius * math.sin(angle)))
    draw.polygon(inner, fill=(255, 194, 145, 255))

    png = ROOT / "iskra.png"
    ico = ROOT / "iskra.ico"
    image.save(png)
    image.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


if __name__ == "__main__":
    print(build())
