# -*- coding: utf-8 -*-
"""Цены топлива: РБ (АЗС) + соседи по АИ-95. Источник-агрегатор kramba.by.

Светлая инфографика, ежедневный пост в 12:00.
"""
import re

import requests

import config
import theme
from theme import (BORDER, GREEN, MUTED, PANEL, TEXT, TEAL, BLUE, canvas,
                   fmt_dec, footer, header, panel, save_png, top_stripe,
                   watermark)

_UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")}

_HDR, _PAD, _FOOT = 178, 44, 96
_CARD_H, _CARD_GAP = 120, 16
_ROW_H = 64


def _eur_byn():
    """Курс EUR в BYN с api.nbrb.by (None при сбое)."""
    try:
        js = requests.get(config.NBRB_RATES_URL, headers=_UA,
                          timeout=config.HTTP_TIMEOUT).json()
        arr = js if isinstance(js, list) else js.get("ExchangeRates", [])
        for x in arr:
            if x.get("Cur_Abbreviation") == "EUR":
                return float(x["Cur_OfficialRate"]) / float(x.get("Cur_Scale") or 1)
    except Exception:
        return None
    return None


def fetch_fuel():
    r = requests.get(config.KRAMBA_FUEL_URL, headers=_UA,
                     timeout=config.HTTP_TIMEOUT)
    r.raise_for_status()
    html = r.text
    m = re.search(r"На\s+(\d{2}\.\d{2}\.\d{4}):\s*АИ-92\s*[—–-]\s*(\d+,\d+)[,;]?\s*"
                  r"АИ-95\s*[—–-]\s*(\d+,\d+)[,;]?\s*АИ-98\s*[—–-]\s*(\d+,\d+)[,;]?\s*"
                  r"дизель\s*[—–-]\s*(\d+,\d+)[,;]?\s*газ\s*[—–-]\s*(\d+,\d+)",
                  html)
    if not m:
        raise RuntimeError("fuel: не распознан блок цен РБ")
    date_s = m.group(1)
    by = [("АИ-92", m.group(2)), ("АИ-95", m.group(3)), ("АИ-98", m.group(4)),
          ("ДТ", m.group(5)), ("ГПГ (пропан)", m.group(6))]
    txt = re.sub(r"<[^>]+>", " ", html)
    txt = re.sub(r"\s+", " ", txt)
    nb_byn = []
    ai95_by = float(m.group(3).replace(",", "."))
    nb_byn.append(("Беларусь", ai95_by))
    for ru_name, variants in (("Польша", ("Польша", "Польша")),
                             ("Литва", ("Литва",)),
                             ("Латвия", ("Латвія", "Латвия")),
                             ("Россия", ("Расія", "Россия"))):
        for v in variants:
            mm = re.search(re.escape(v) + r"(?:\s*\(средняя\))?\s+(\d+,\d{2})", txt)
            if mm:
                nb_byn.append((ru_name, float(mm.group(1).replace(",", "."))))
                break
    # европейские цены показываем в EUR (пересчёт по официальному курсу НБРБ)
    eur = _eur_byn()
    if eur:
        neighbors = [(n, round(v / eur, 2)) for n, v in nb_byn]
        unit = "EUR"
    else:
        neighbors, unit = nb_byn, "BYN"
    return {"date": date_s, "by": by, "neighbors": neighbors,
            "unit": unit, "src": config.FUEL_SOURCE}


def build_image(data, as_of, watermark_text, source):
    W, M = 1080, 44
    by = data["by"]
    nb = sorted(data["neighbors"], key=lambda t: -t[1])
    grid_rows = (len(by) + 2) // 3
    H = (_HDR + _PAD + grid_rows * (_CARD_H + _CARD_GAP) + 70
         + len(nb) * _ROW_H + _PAD + _FOOT)
    pal = theme.LIGHT
    img, d = canvas(W, H, pal)
    top_stripe(d, W)
    header(d, W, M, "ТОПЛИВО",
           f"цены на АЗС · Беларусь и соседи · {data['date']}", as_of, pal)
    # --- сетка цен РБ ---
    d.text((M, _HDR), "Беларусь, BYN за литр",
           font=theme.font("bold", 30), fill=TEXT)
    y = _HDR + 44
    cw = (W - 2 * M - 2 * _CARD_GAP) / 3
    for i, (name, val) in enumerate(by):
        row, col = divmod(i, 3)
        x = M + col * (cw + _CARD_GAP)
        yy = y + row * (_CARD_H + _CARD_GAP)
        panel(d, (x, yy, x + cw, yy + _CARD_H), radius=16, fill=PANEL,
              outline=BORDER, width=2)
        d.text((x + 20, yy + 16), name, font=theme.font("bold", 26), fill=MUTED)
        d.text((x + 20, yy + 52), val, font=theme.font("bold", 44), fill=TEXT)
        d.text((x + 20 + d.textlength(val, font=theme.font("bold", 44)) + 8,
                yy + 74), "BYN/л", font=theme.font("reg", 22), fill=MUTED)
    y += grid_rows * (_CARD_H + _CARD_GAP) + 26
    # --- бары АИ-95 по странам (в EUR; fallback BYN) ---
    unit = data.get("unit", "BYN")
    sym = "EUR" if unit == "EUR" else "BYN"
    d.text((M, y), f"АИ-95 по странам, {sym} за литр",
           font=theme.font("bold", 30), fill=TEXT)
    if unit == "EUR":
        d.text((W - M, y + 6), "пересчёт по курсу НБРБ",
               font=theme.font("ital", 22), fill=MUTED, anchor="ra")
    y += 44
    maxv = max(v for _, v in nb) or 1.0
    bar_x0, bar_x1 = M, W - M - 190
    for name, v in nb:
        is_by = name == "Беларусь"
        col = TEAL if is_by else (BLUE if name == "Польша" else MUTED)
        d.text((M, y + 14), name, font=theme.font("reg", 28),
               fill=TEAL if is_by else TEXT)
        bx0 = M + 200
        full = bar_x1 - bx0
        d.rounded_rectangle((bx0, y + 12, bar_x1, y + 40), radius=13,
                            fill=pal["TRACK"])
        wpx = max(int(full * (v / maxv)), 6)
        d.rounded_rectangle((bx0, y + 12, bx0 + wpx, y + 40), radius=13,
                            fill=col)
        d.text((W - M, y + 12), fmt_dec(v, 2), font=theme.font("bold", 34),
               fill=col, anchor="ra")
        y += _ROW_H
    footer(d, W, M, y + 10, source, watermark_text, pal)
    watermark(img, watermark_text, pal)
    return save_png(img)


def build_text(data, as_of, source):
    by = dict(data["by"])
    unit = data.get("unit", "BYN")
    usuf = "€" if unit == "EUR" else ""
    nb = "  ".join(f"{n} {fmt_dec(v,2)}{usuf}" for n, v in data["neighbors"]
                   if n != "Беларусь")
    return ("⛽ <b>Топливо</b> — " + data["date"] + "\n"
            "🇧🇾 АИ-95 <b>" + by.get("АИ-95", "—") + "</b> · АИ-92 " +
            by.get("АИ-92", "—") + " · ДТ " + by.get("ДТ", "—") +
            " · ГПГ " + by.get("ГПГ (пропан)", "—") + " BYN/л\n"
            "АИ-95 у соседей" + (" (EUR, курс НБРБ): " if unit == "EUR"
                                  else ": ") + nb + "\n\nДанные: " + source)