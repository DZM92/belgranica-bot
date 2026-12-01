# -*- coding: utf-8 -*-
"""Праздники и торговые воскресенья в Польше: расчёт + светлая инфографика.

Пост по средам. Магазины закрыты: в каждое воскресенье, кроме Niedziel
Handlowa (список на год в config.TRADING_SUNDAYS), и в официальные праздники.
"""
import datetime as _d
import calendar as _cal

import config
import theme
from theme import (BORDER, GREEN, MUTED, PANEL, RED, TEXT, TEAL, canvas,
                   footer, header, panel, save_png, top_stripe, watermark)

WD = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def _easter(y: int) -> _d.date:
    """Вычисление дате Пасхи (gregorian computus)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return _d.date(y, month, day)


def holidays_year(y: int):
    e = _easter(y)
    fixed = {
        (1, 1): "Новый год", (1, 6): "Крещение (Три волхва)",
        (5, 1): "Праздник труда", (5, 3): "День Конституции 3 мая",
        (8, 15): "Успение Пресв. Девы Марии", (11, 1): "День всех святых",
        (11, 11): "День независимости", (12, 25): "Рождество (1-й день)",
        (12, 26): "Рождество (2-й день)",
    }
    out = {}
    for (mo, dd), nm in fixed.items():
        out[_d.date(y, mo, dd)] = nm
    out[e] = "Пасха (Wielkanoc)"
    out[e + _d.timedelta(days=1)] = "Пасхальный понедельник"
    out[e + _d.timedelta(days=49)] = "Зеленые святки (Троица)"
    out[e + _d.timedelta(days=60)] = "Тело Христово"
    return out


def trading_sundays(y: int):
    try:
        return {_d.date.fromisoformat(x) for x in config.TRADING_SUNDAYS[y]}
    except KeyError:
        return None


def _is_trading(day: _d.date) -> bool | None:
    ts = trading_sundays(day.year)
    if ts is None:
        return None
    hol = holidays_year(day.year)
    return day in ts and day not in hol


def upcoming(as_of, horizon_days=14):
    base = as_of.date() if isinstance(as_of, _d.datetime) else as_of
    hol = {}
    for y in (base.year, base.year + 1):
        hol.update(holidays_year(y))
    nxt = sorted((d, n) for d, n in hol.items()
                 if base <= d <= base + _d.timedelta(days=horizon_days))
    sundays = []
    dd = base
    while len(sundays) < 3:
        dd += _d.timedelta(days=1)
        if dd.weekday() == 6:
            sundays.append((dd, _is_trading(dd)))
    return nxt, sundays


def build_image(as_of, watermark_text, horizon_days=14):
    W, M = 1080, 44
    hol, sundays = upcoming(as_of, horizon_days)
    ts_year = trading_sundays(as_of.year)
    _HDR, _PAD, _FOOT, _ROW = 178, 30, 96, 56
    H = (_HDR + _PAD + 52 + len(sundays) * _ROW + 52
         + (max(len(hol), 1) * _ROW + 44) + 44 + _PAD + _FOOT)
    pal = theme.LIGHT
    img, d = canvas(W, H, pal)
    top_stripe(d, W)
    header(d, W, M, "ВЫХОДНЫЕ В ПОЛЬШЕ",
           "когда закрыты магазины", as_of, pal)
    y = _HDR + 10
    d.text((M, y), "Ближайшие воскресенья", font=theme.font("bold", 30),
           fill=TEXT)
    y += 46
    for day, tr in sundays:
        panel(d, (M, y, W - M, y + _ROW - 10), radius=14, fill=PANEL,
              outline=BORDER, width=2)
        ds = day.strftime("%d.%m") + " (вс)"
        d.text((M + 22, y + 12), ds, font=theme.font("bold", 28), fill=TEXT)
        if tr is None:
            txt, col = "календарь не опубликован", MUTED
        elif tr:
            txt, col = "ТОРГОВАЯ · открыто", GREEN
        else:
            txt, col = "неторговая · закрыто", RED
        d.text((W - M - 22, y + 12), txt, font=theme.font("bold", 26),
               fill=col, anchor="ra")
        y += _ROW
    y += 16
    d.text((M, y), f"Праздники (всё закрыто, след. {horizon_days} дн.)",
           font=theme.font("bold", 30), fill=TEXT)
    y += 46
    if not hol:
        d.text((M + 10, y + 6), "в ближайшие 2 недели праздников нет",
               font=theme.font("ital", 28), fill=MUTED)
        y += _ROW
    else:
        for day, nm in hol[:4]:
            d.text((M + 22, y + 6),
                   f"{day.strftime('%d.%m')} ({WD[day.weekday()]})",
                   font=theme.font("bold", 28), fill=TEAL)
            d.text((M + 180, y + 8), nm, font=theme.font("reg", 26), fill=TEXT)
            y += _ROW
    y += 10
    d.text((M, y), "Магазины в Польше закрыты каждое воскресенье, кроме торговых,",
           font=theme.font("ital", 23), fill=MUTED)
    d.text((M, y + 28), "список торговых воскресений утверждает сейм (праздники - всегда выходные).",
           font=theme.font("ital", 23), fill=MUTED)
    footer(d, W, M, y + 56,
           "kalendarz handlowy (ustawa) · kalendarzswiat.pl", watermark_text, pal)
    watermark(img, watermark_text, pal)
    return save_png(img)


def build_text(as_of, watermark_text, horizon_days=14):
    hol, sundays = upcoming(as_of, horizon_days)
    ln = [f"🛒 <b>Выходные в Польше</b> — {as_of.strftime('%d.%m.%Y')}", ""]
    for day, tr in sundays:
        st = "—" if tr is None else ("🟢 торговое" if tr else "🔴 закрыто")
        ln.append(f"📅 {day.strftime('%d.%m')} (вс): {st}")
    if hol:
        ln.append("")
        for day, nm in hol[:3]:
            ln.append(f"🎉 {day.strftime('%d.%m')} ({WD[day.weekday()]}) — {nm}")
    else:
        ln.append("\n🗓️ в ближайшие 2 недели праздников нет")
    return "\n".join(ln)