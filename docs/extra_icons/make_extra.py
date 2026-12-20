"""Генератор дополнительных иконок лаунчера (не сезонных): PNG 256 и ICO."""

from __future__ import annotations

import math
import pathlib
import random

from PIL import Image, ImageDraw, ImageFilter

ROOT = pathlib.Path(r"C:\Users\FAZA-PC\OneDrive\Документы\deepseek-harness\default-workspace\iskra-launcher")
DEST = ROOT / "docs" / "extra_icons"
SIZE = 512
random.seed(7)


def gradient(c1, c2, diagonal=True):
    img = Image.new("RGB", (SIZE, SIZE), c1)
    draw = ImageDraw.Draw(img)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.line([(0, y), (SIZE, y)], fill=(r, g, b))
    return img


def blob(img, cx, cy, radius, color, strength=0.55, blur=80):
    layer = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=color)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    base = img.convert("RGB")
    px = layer.load()
    bp = base.load()
    for y in range(0, SIZE, 2):
        for x in range(0, SIZE, 2):
            r, g, b = px[x, y]
            if r or g or b:
                br, bg, bb = bp[x, y]
                br = min(255, int(br + r * strength))
                bg = min(255, int(bg + g * strength))
                bb = min(255, int(bb + b * strength))
                for dx in (0, 1):
                    for dy in (0, 1):
                        if x + dx < SIZE and y + dy < SIZE:
                            bp[x + dx, y + dy] = (br, bg, bb)
    return base


def rounded_mask(radius, inset=0):
    mask = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([inset, inset, SIZE - 1 - inset, SIZE - 1 - inset],
                        radius=radius, fill=255)
    return mask


def scene_frame(img, radius=64, frame_color=(220, 230, 255), frame_width=10, glow=36):
    base = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    mask = rounded_mask(radius, 12)
    base.paste(img, (0, 0), mask)
    glow_layer = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    gd.rounded_rectangle([12, 12, SIZE - 13, SIZE - 13], radius=radius,
                         outline=frame_color, width=frame_width * 2)
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(glow))
    base = Image.composite(glow_layer, base, glow_layer.convert("L").point(lambda v: min(255, int(v * 0.55))))
    out = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    out.paste(base, (0, 0))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle([12, 12, SIZE - 13, SIZE - 13], radius=radius,
                        outline=frame_color, width=frame_width)
    d.rounded_rectangle([12, 12, SIZE - 13, SIZE - 13], radius=radius,
                        outline=(255, 255, 255), width=2)
    return out


def spark_polygon(cx, cy, r, inner=0.32):
    """Четырёхлучевая искра как в логотипе: острые лучи, ровные грани."""
    points = []
    for i in range(8):
        angle = math.radians(-90 + i * 45)
        if i % 2 == 0:
            if i in (0, 4):
                radius = r * 1.06
            else:
                radius = r * 0.94
        else:
            radius = r * inner
        points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    return points


def _lighten(color, amount):
    return tuple(min(255, int(c + (255 - c) * amount)) for c in color)


def draw_spark(img, cx, cy, r, color, core=(255, 255, 255), glow=60):
    canvas = img.convert("RGB")
    glow_layer = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    gd.polygon(spark_polygon(cx, cy, r), fill=color)
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(glow))
    base = Image.composite(glow_layer, canvas, glow_layer.convert("L").point(lambda v: min(255, int(v * 0.65))))
    out = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    out.paste(base, (0, 0))
    d = ImageDraw.Draw(out)
    # большая искра с чуть затемнённой кромкой
    d.polygon(spark_polygon(cx, cy, r * 1.02), fill=tuple(max(0, int(c * 0.82)) for c in color))
    d.polygon(spark_polygon(cx, cy, r), fill=color)
    # светлая середина
    d.polygon(spark_polygon(cx, cy, r * 0.60), fill=_lighten(color, 0.35))
    d.polygon(spark_polygon(cx, cy, r * 0.34), fill=_lighten(color, 0.65))
    d.polygon(spark_polygon(cx, cy, r * 0.17), fill=core)
    return out


def stars(img, count=60, colors=((255, 255, 255),), seed=1):
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img)
    for _ in range(count):
        x = rnd.randint(30, SIZE - 30)
        y = rnd.randint(30, SIZE - 30)
        s = rnd.choice([1, 1, 2, 2, 3])
        c = rnd.choice(colors)
        d.ellipse([x - s, y - s, x + s, y + s], fill=c)
    return img


def save(name, img):
    img = img.resize((256, 256), Image.LANCZOS)
    img.save(DEST / f"{name}.png")
    img.save(DEST / f"{name}.ico", format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                                                         (64, 64), (128, 128), (256, 256)])
    print("готово:", name)


def build_all():
    # 1. Космос
    img = gradient((6, 8, 28), (22, 14, 54))
    img = blob(img, 140, 130, 160, (60, 40, 140), 0.5)
    img = blob(img, 390, 380, 170, (30, 90, 160), 0.45)
    img = blob(img, 360, 120, 110, (120, 40, 140), 0.35)
    img = stars(img, 90, ((255, 255, 255), (190, 220, 255), (255, 230, 190)))
    img = draw_spark(img, 256, 256, 150, (150, 210, 255))
    save("space", scene_frame(img, frame_color=(150, 190, 255)))

    # 2. Огонь
    img = gradient((12, 4, 2), (70, 14, 4))
    img = blob(img, 256, 430, 220, (220, 70, 10), 0.7)
    d = ImageDraw.Draw(img)
    for i in range(14):
        x = 40 + i * 32
        h = 100 + (i * 37) % 90
        d.polygon([(x, 460), (x + 18, 460 - h), (x + 36, 460)], fill=(240, 90, 10))
        d.polygon([(x + 8, 460), (x + 18, 460 - h * 0.6), (x + 28, 460)], fill=(255, 190, 40))
    img = draw_spark(img, 256, 230, 140, (255, 150, 30), core=(255, 250, 220))
    save("fire", scene_frame(img, frame_color=(255, 170, 60)))

    # 3. Пиксель (8 бит)
    img = gradient((10, 16, 36), (20, 40, 80))
    d = ImageDraw.Draw(img)
    cell = 16
    rnd = random.Random(3)
    for gx in range(0, SIZE, cell):
        for gy in range(0, SIZE, cell):
            if rnd.random() < 0.08:
                d.rectangle([gx, gy, gx + cell - 2, gy + cell - 2], fill=(60, 140, 220))
    for _ in range(40):
        x = rnd.randrange(0, SIZE, cell)
        y = rnd.randrange(0, SIZE, cell)
        d.rectangle([x, y, x + cell - 6, y + cell - 6], fill=(200, 230, 255))
    # пиксельная искра
    px = 14
    pattern = [
        "....1....",
        "....1....",
        "....1....",
        "....1....",
        "111111111",
        "....1....",
        "....1....",
        "....1....",
        "....1....",
    ]
    ox = 256 - 4 * px - px // 2
    oy = 256 - 4 * px - px // 2
    for ry, row in enumerate(pattern):
        for rx, ch in enumerate(row):
            if ch == "1":
                x = ox + rx * px
                y = oy + ry * px
                d.rectangle([x, y, x + px - 2, y + px - 2], fill=(255, 235, 120))
                if (rx, ry) in ((4, 4),):
                    d.rectangle([x + 3, y + 3, x + px - 5, y + px - 5], fill=(255, 255, 255))
    save("pixel", scene_frame(img, radius=36, frame_color=(120, 200, 255), frame_width=12, glow=20))

    # 4. Неон
    img = gradient((8, 4, 18), (26, 6, 40))
    d = ImageDraw.Draw(img)
    for i in range(0, SIZE, 48):
        d.line([(i, 0), (i, SIZE)], fill=(120, 20, 160), width=2)
        d.line([(0, i), (SIZE, i)], fill=(0, 140, 160), width=2)
    img = draw_spark(img, 256, 256, 150, (255, 60, 220), core=(220, 255, 255))
    save("neon", scene_frame(img, frame_color=(255, 80, 230)))

    # 5. Океан
    img = gradient((4, 24, 60), (8, 80, 130))
    img = blob(img, 256, 140, 190, (30, 120, 190), 0.5)
    d = ImageDraw.Draw(img)
    for k in range(6):
        pts = []
        for x in range(0, SIZE + 1, 16):
            y = 360 + k * 26 + int(math.sin(x / 40.0 + k) * 16)
            pts.append((x, y))
        d.line(pts, fill=(120, 210, 255) if k % 2 == 0 else (60, 160, 220), width=5)
    img = draw_spark(img, 256, 220, 150, (120, 230, 255), core=(240, 255, 255))
    save("ocean", scene_frame(img, frame_color=(100, 210, 255)))

    # 6. Пустыня
    img = gradient((60, 26, 8), (150, 80, 20))
    img = blob(img, 380, 120, 130, (255, 190, 90), 0.6)
    d = ImageDraw.Draw(img)
    d.ellipse([-120, 380, 420, 620], fill=(180, 100, 30))
    d.ellipse([180, 420, 700, 660], fill=(140, 74, 20))
    d.ellipse([300, 360, 560, 480], fill=(255, 200, 100))
    img = draw_spark(img, 256, 210, 140, (255, 200, 70), core=(255, 250, 230))
    save("desert", scene_frame(img, frame_color=(255, 190, 90)))

    # 7. Киберпанк
    img = gradient((4, 2, 14), (20, 4, 26))
    d = ImageDraw.Draw(img)
    for i in range(0, SIZE, 40):
        d.line([(i, 0), (i, SIZE)], fill=(200, 20, 120), width=2)
        d.line([(0, i), (SIZE, i)], fill=(20, 160, 190), width=2)
    for i in range(8):
        d.line([(256, 300), (i * 80 - 40, SIZE)], fill=(20, 200, 220), width=3)
    img = draw_spark(img, 256, 200, 140, (255, 40, 170), core=(180, 255, 255))
    save("cyber", scene_frame(img, frame_color=(255, 60, 190)))

    # 8. Изумруд
    img = gradient((2, 24, 14), (6, 70, 36))
    img = blob(img, 120, 380, 180, (20, 140, 70), 0.5)
    img = blob(img, 410, 140, 160, (30, 170, 90), 0.45)
    img = stars(img, 30, ((180, 255, 200),), seed=5)
    img = draw_spark(img, 256, 256, 150, (120, 255, 180), core=(240, 255, 245))
    save("emerald", scene_frame(img, frame_color=(120, 255, 170)))

    # 9. Гроза
    img = gradient((6, 8, 20), (20, 26, 48))
    img = blob(img, 140, 130, 150, (80, 90, 120), 0.5)
    img = blob(img, 380, 140, 140, (60, 70, 100), 0.5)
    d = ImageDraw.Draw(img)
    for bolt in (((256, 60), (232, 200), (262, 200), (232, 330)),
                 ((380, 120), (362, 230), (384, 230), (362, 320)),
                 ((120, 150), (106, 240), (124, 240), (106, 320))):
        d.line(bolt, fill=(200, 230, 255), width=8, joint="curve")
    img = draw_spark(img, 256, 250, 150, (190, 225, 255), core=(255, 255, 255))
    save("storm", scene_frame(img, frame_color=(180, 210, 255)))

    # 10. Минимал
    img = gradient((16, 17, 22), (30, 32, 40))
    img = blob(img, 256, 256, 170, (70, 74, 90), 0.4)
    img = draw_spark(img, 256, 256, 160, (235, 235, 245), core=(255, 255, 255))
    save("minimal", scene_frame(img, radius=72, frame_color=(170, 174, 190), frame_width=8, glow=26))


if __name__ == "__main__":
    build_all()
