# -*- coding: utf-8 -*-
"""Цены топлива по национальным источникам.

Польша   e-petrol.pl (REFLEX, средние, PLN -> EUR по кроссу NBP/НБРБ)
Литва    pigiausidegalai.lt (средние LEA, EUR)
Латвия   auto-abc.lv (средние, EUR)
Россия   petrolplus.ru/fuelindex (индекс по 17 000 АЗС, RUB -> EUR НБРБ)
Беларусь kramba.by (данные АЗС, BYN -> EUR НБРБ)
Ежедневный пост 12:00. Страну без данных показываем «—», не роняя сводку.
"""
import html as _html
import re

import requests

import config
import theme
from theme import (BORDER, GREEN, MUTED, PANEL, TEXT, TEAL, BLUE, canvas,
                   fmt_dec, footer, header, panel, save_png, top_stripe,
                   watermark)

_UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")}

_HDR = 178
_SYM = {"BYN": "Br", "EUR": "\u20ac", "RUB": "\u20bd"}


def _get(url):
    resp = requests.get(url, headers=_UA, timeout=config.HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.text


def _txt(html):
    t = _html.unescape(re.sub(r"<[^>]+>", " ", html))
    return re.sub(r"\s+", " ", t)


def _num(s):
    return float(s.replace(",", "."))


# ---------------- country fetchers: (pb95, dt, date) или None ----------------

def _pl():
    t = _txt(_get(config.FUEL_PL_URL))
    i = t.lower().find("ogólnopolsk".lower() if False else "og\u00f3lnopolsk")
    seg = t[:i] if i > 0 else t[:4000]
    rows = re.findall(r"(20\d\d-\d\d-\d\d)((?:\s+\d+,\d+){3,4})", seg)
    if not rows:
        return None
    d, vals = rows[0]  # таблица от новых к старым
    v = vals.split()
    pb95 = _num(v[1]) if len(v) >= 2 else _num(v[0])
    on = _num(v[2]) if len(v) >= 3 else _num(v[1])
    return {"pb95_pln": pb95, "dt_pln": on, "date": d}


def _lt():
    t = _txt(_get(config.FUEL_LT_URL))
    i = t.find("Vidutin")
    t = t[i:i + 400] if i >= 0 else t
    m95 = re.search(r"Benzinas 95\s+([\d.]+)", t)
    md = re.search(r"Dyzelinas\s+([\d.]+)", t)
    mdte = re.search(r"Atnaujinta:\s*(20\d\d-\d\d-\d\d)", t)
    if not (m95 and md):
        return None
    return {"pb95": float(m95.group(1)), "dt": float(md.group(1)),
            "date": mdte.group(1) if mdte else ""}


def _lv():
    t = _txt(_get(config.FUEL_LV_URL))
    m95 = re.search(r"95\.markas benz.*?cena[^€]*€\s?([\d.,]+)", t, re.I)
    if not m95:
        m95 = re.search(r"Benz.*?cena\s*95[^€]*€\s?([\d.,]+)", t, re.I)
    md = re.search(r"D.*?degvielas litra cena[^€]*€\s?([\d.,]+)", t, re.I)
    if not md:
        md = re.search(r"D.*?degvielas cena[^€]*€\s?([\d.,]+)", t, re.I)
    if not (m95 and md):
        return None
    return {"pb95": _num(m95.group(1)), "dt": _num(md.group(1)), "date": ""}


def _ru():
    t = _txt(_get(config.FUEL_RU_URL))
    m95 = re.search(r"АИ-95\s*Сейчас\s*([\d,]+)\s*р", t)
    md = re.search(r"Дизельное топливо\s*Сейчас\s*([\d,]+)\s*р", t)
    if not (m95 and md):
        return None
    return {"pb95": _num(m95.group(1)), "dt": _num(md.group(1)), "date": ""}


def _by():
    html = _get(config.KRAMBA_FUEL_URL)
    m = re.search(r"На (\d\d\.\d\d\.\d{4}): АИ-92 . (\d+,\d+), АИ-95 . (\d+,\d+), "
                  r"АИ-98 . \d+,\d+, дизель . (\d+,\d+)", _txt(html))
    if not m:
        m = re.search(r"На (\d\d\.\d\d\.\d{4}):.*?АИ-95\D+(\d+,\d+).*?дизел\D+(\d+,\d+)",
                      _txt(html))
        if not m:
            return None
        return {"pb95": _num(m.group(2)), "dt": _num(m.group(3)),
                "date": m.group(1)}
    return {"pb95": _num(m.group(3)), "dt": _num(m.group(4)), "date": m.group(1)}


def _try(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return None


def fetch_fuel(fx=None):
    """fx: dict(eur_byn, pln_byn, rub_byn) — BYN за 1 ед. (курсы НБРБ).

    Валюты стран: PLN -> EUR по кроссу NBP (через НБРБ), BYN и RUB -> EUR
    по курсам НБРБ. Без курсов строки остаются в локальной валюте.
    """
    out = {"src": config.FUEL_SOURCE}
    pl, lt, lv, ru, by = (_try(f) for f in (_pl, _lt, _lv, _ru, _by))
    eur_byn = fx.get("eur_byn") if fx else None
    pln_byn = fx.get("pln_byn") if fx else None
    rub_byn = fx.get("rub_byn") if fx else None

    def to_eur(v, cur):
        if not eur_byn or cur == "EUR":
            return v, cur
        if cur == "BYN":
            return v / eur_byn, "EUR"
        if cur == "PLN" and pln_byn:
            return v * (pln_byn / eur_byn), "EUR"
        if cur == "RUB" and rub_byn:
            return v * (rub_byn / eur_byn), "EUR"
        return v, cur

    raw = (("Беларусь", by, "BYN", "pb95", "dt"),
           ("Польша", pl, "PLN", "pb95_pln", "dt_pln"),
           ("Литва", lt, "EUR", "pb95", "dt"),
           ("Латвия", lv, "EUR", "pb95", "dt"),
           ("Россия", ru, "RUB", "pb95", "dt"))
    rows = []
    for name, src, cur, k95, kdt in raw:
        if not src:
            continue
        a, c1 = to_eur(src[k95], cur)
        b, _ = to_eur(src[kdt], cur)
        rows.append((name, a, b, c1, src.get("date", "")))
    if not rows:
        raise RuntimeError("все источники топлива недоступны")
    out["rows"] = rows
    return out


# ---------------- rendering ----------------

_ROW_H = 64


def build_image(data, as_of, watermark_text, source):
    pal = theme.LIGHT
    W, M = 1080, 44
    rows = data["rows"]
    H = _HDR + 70 + len(rows) * _ROW_H + 66 + 96 + 30
    img, d = canvas(W, H, pal)
    top_stripe(d, W)
    header(d, W, M, "ТОПЛИВО",
           "средние цены на АЗС · 95 и ДТ (дизель)", as_of, pal)

    y = _HDR
    # заголовки колонок
    d.text((M, y + 10), "Страна", font=theme.font("bold", 26), fill=MUTED)
    for tx, xx in (("АИ-95", W - M - 520), ("ДТ (дизель)", W - M - 280)):
        d.text((xx, y + 10), tx, font=theme.font("bold", 26), fill=MUTED,
               anchor="ra")
    y += 46

    for name, p95, pdt, cur, dt in rows:
        panel(d, (M, y, W - M, y + _ROW_H - 10), radius=14)
        d.text((M + 24, y + 16), name, font=theme.font("bold", 30), fill=TEXT)
        if dt:
            dd = dt[8:10] + "." + dt[5:7] if dt.startswith("20") else dt[:5]
            d.text((M + 260, y + 22), "· " + dd,
                   font=theme.font("reg", 22), fill=MUTED)
        sym = _SYM.get(cur, cur)
        col = TEAL if name == "Беларусь" else TEXT
        for val, xx in ((p95, W - M - 500), (pdt, W - M - 260)):
            d.text((xx, y + 14), fmt_dec(val, 2) + " " + sym,
                   font=theme.font("bold", 32), fill=col, anchor="ra")
        d.text((W - M - 240, y + 22), cur, font=theme.font("reg", 20),
               fill=MUTED)
        y += _ROW_H

    y += 12
    curs = {c for _, _, _, c, _ in rows}
    note = ("Все цены в EUR: PLN — кросс NBP, BYN и RUB — курсы НБРБ"
            if curs == {"EUR"} else
            "часть цен в локальной валюте (курсы временно недоступны)")
    d.text((M, y), note, font=theme.font("ital", 22), fill=MUTED)
    watermark(img, watermark_text, pal)
    footer(d, W, M, y + 40, source, watermark_text, pal)
    return save_png(img)


def build_text(data, as_of, source):
    lines = ["⛽ <b>Топливо: 95 и дизель</b> — " + as_of.strftime("%d.%m.%Y")]
    for name, p95, pdt, cur, dt in data["rows"]:
        sym = _SYM.get(cur, cur)
        lines.append(f"<b>{name}</b>: 95 — {fmt_dec(p95,2)} {sym} · "
                     f"ДТ — {fmt_dec(pdt,2)} {sym}")
    lines += ["", "Данные: " + source]
    return "\n".join(lines)
