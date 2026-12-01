# -*- coding: utf-8 -*-
"""Светлая дизайн-система инфографик t.me/belgranica (Pillow)."""
import io

from PIL import Image, ImageDraw, ImageFont

# ---------------- палитра (светлая) ----------------
BG_TOP = (250, 251, 253)
BG_BOT = (233, 238, 245)
PANEL = (255, 255, 255)
BORDER = (211, 220, 231)
TRACK = (225, 232, 240)
GRID = (222, 229, 238)
TEXT = (24, 34, 46)
MUTED = (104, 119, 136)
GREEN = (21, 128, 61)
TEAL = (13, 124, 110)
AMBER = (184, 122, 8)
ORANGE = (214, 96, 20)
RED = (205, 52, 52)
BLUE = (43, 102, 205)
PURPLE = (124, 84, 194)
FLAG_G = (0, 150, 57)
FLAG_R = (210, 39, 46)
WM_COLOR = (52, 72, 96)  # цвет водяного знака на светлом фоне

# ---- палитры: светлая (по умолчанию) и тёмная (вечерний выпуск очередей) ----
LIGHT = dict(BG_TOP=BG_TOP, BG_BOT=BG_BOT, PANEL=PANEL, BORDER=BORDER,
             TRACK=TRACK, GRID=GRID, TEXT=TEXT, MUTED=MUTED, GREEN=GREEN,
             TEAL=TEAL, AMBER=AMBER, ORANGE=ORANGE, RED=RED, BLUE=BLUE,
             PURPLE=PURPLE, WM_COLOR=WM_COLOR, WM_ALPHA=0.06)
DARK = dict(BG_TOP=(13, 24, 39), BG_BOT=(9, 16, 28), PANEL=(22, 36, 56),
            BORDER=(41, 60, 86), TRACK=(31, 47, 70), GRID=(40, 58, 84),
            TEXT=(238, 244, 251), MUTED=(148, 168, 192), GREEN=(46, 204, 125),
            TEAL=(45, 212, 191), AMBER=(241, 196, 75), ORANGE=(255, 159, 67),
            RED=(239, 90, 84), BLUE=(110, 168, 255), PURPLE=(167, 139, 250),
            WM_COLOR=(255, 255, 255), WM_ALPHA=0.075)
PALETTES = {"light": LIGHT, "dark": DARK}


def get(mode: str) -> dict:
    return PALETTES.get(mode or "light", LIGHT)

FONT_CANDIDATES = {
    "reg": ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/liberation/LiberationSans-Regular.ttf"],
    "bold": ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/liberation/LiberationSans-Bold.ttf"],
    "ital": ["C:/Windows/Fonts/ariali.ttf", "C:/Windows/Fonts/segoeuii.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
             "/usr/share/fonts/truetype/liberation/liberation/LiberationSans-Italic.ttf"],
}
_FONT_CACHE: dict = {}


def font(style: str, size: int) -> ImageFont.FreeTypeFont:
    key = (style, size)
    if key not in _FONT_CACHE:
        f = None
        for path in FONT_CANDIDATES.get(style, []):
            try:
                f = ImageFont.truetype(path, size)
                break
            except OSError:
                continue
        if f is None:
            f = ImageFont.load_default()
        _FONT_CACHE[key] = f
    return _FONT_CACHE[key]


def fmt_int(n) -> str:
    try:
        return f"{int(n):,}".replace(",", " ")
    except (TypeError, ValueError):
        return "—"


def fmt_dec(x, nd: int = 4) -> str:
    """Европейский формат: запятая-десятичная, пробел в тысячах."""
    try:
        s = f"{float(x):,.{nd}f}"
        i, _, d = s.partition(".")
        i = i.replace(",", " ")
        return i + ("," + d if d else "")
    except (TypeError, ValueError):
        return "—"


def canvas(w: int, h: int, p: dict | None = None):
    """Градиентный фон нужной темы; возвращает (img RGBA, draw)."""
    p = p or LIGHT
    base = Image.new("RGB", (w, h))
    px = base.load()
    top, bot = p["BG_TOP"], p["BG_BOT"]
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    img = base.convert("RGBA")
    return img, ImageDraw.Draw(img)


def top_stripe(d: ImageDraw.ImageDraw, w: int) -> None:
    d.rectangle((0, 0, w, 6), fill=FLAG_G)
    d.rectangle((0, 6, w, 10), fill=FLAG_R)


def panel(d: ImageDraw.ImageDraw, xy, radius=18, fill=PANEL, outline=BORDER,
          width=2) -> None:
    d.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def watermark(img: "Image.Image", text: str, p: dict | None = None,
              alpha_frac: float | None = None,
              size: int = 64, angle: int = 28) -> None:
    """Диагональный повтор полупрозрачного текста по всему холсту."""
    p = p or LIGHT
    if alpha_frac is None:
        alpha_frac = p["WM_ALPHA"]
    W, H = img.size
    tile = Image.new("RGBA", (900, 200), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.text((10, 60), text, font=font("bold", size), fill=p["WM_COLOR"] + (255,))
    bbox = tile.getbbox()
    if not bbox:
        return
    tile = tile.crop(bbox).rotate(angle, expand=True, resample=Image.BICUBIC)
    tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha_frac)))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tw, th = tile.size
    y, row = -th, 0
    while y < H + th:
        x = (-tw // 2) if row % 2 else -40
        while x < W + tw:
            layer.alpha_composite(tile, (x, y))
            x += int(tw * 1.15)
        y += int(th * 1.35)
        row += 1
    img.alpha_composite(layer)


def header(d: ImageDraw.ImageDraw, W: int, M: int, title: str, subtitle: str,
           as_of, p: dict | None = None) -> None:
    """Единая шапка: заголовок+подзаголовок слева, время справа."""
    p = p or LIGHT
    d.text((M, 36), title, font=font("bold", 52), fill=p["TEXT"])
    d.text((M, 104), subtitle, font=font("reg", 30), fill=p["MUTED"])
    d.text((W - M, 34), as_of.strftime("%H:%M"), font=font("bold", 56),
           fill=p["TEAL"], anchor="ra")
    d.text((W - M, 100), f"{as_of.strftime('%d.%m.%Y')} · Минск",
           font=font("reg", 28), fill=p["MUTED"], anchor="ra")


def footer(d: ImageDraw.ImageDraw, W: int, M: int, y: int, source: str,
           brand: str, p: dict | None = None) -> None:
    p = p or LIGHT
    d.line((M, y, W - M, y), fill=p["GRID"], width=2)
    text = "Источники: " + source
    # ширина, которую оставили под брэнд справа, + отступ между текстами
    bf = font("bold", 32)
    brand_w = d.textlength(brand, font=bf)
    avail = (W - M) - M - brand_w - 40          # место под левый подпіс
    size = 26
    f = font("reg", size)
    # паменьшаем памер, пакуль подпіс не ўмесціцца, не чапляючы брэнд
    while size > 16 and d.textlength(text, font=f) > avail:
        size -= 2
        f = font("reg", size)
    if d.textlength(text, font=f) > avail:      # усё роўна не ўлез — абразаем
        while text and d.textlength(text + "…", font=f) > avail:
            text = text[:-1]
        text += "…"
    ty = y + 18 if size >= 24 else y + 18 + (26 - size) // 2
    d.text((M, ty), text, font=f, fill=p["MUTED"])
    d.text((W - M, y + 12), brand, font=bf, fill=p["TEAL"], anchor="ra")


def save_png(img: "Image.Image") -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()
