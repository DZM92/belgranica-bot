# -*- coding: utf-8 -*-
"""Цены топлива по национальным источникам.

Польша   e-petrol.pl (REFLEX, средние, PLN -> EUR по кроссу NBP/НБРБ)
Литва    pigiausidegalai.lt (средние LEA, EUR, % изменения)
Латвия   auto-abc.lv (средние, EUR, изменение EUR/нед)
Россия   petrolplus.ru/fuelindex (индекс по 17 000 АЗС, RUB -> EUR НБРБ)
Беларусь kramba.by (данные АЗС, BYN -> EUR НБРБ)
Понедельник раз в 2 недели, 11:00. Страна без данных — «—», сводка не падает.
"""
import html as _html
import re

import requests

import config
import theme
from theme import (BORDER, GREEN, MUTED, PANEL, RED, TEXT, TEAL, canvas,
                   fmt_dec, footer, header, panel, save_png, top_stripe,
                   watermark)

_UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")}

_HDR = 178
_SYM = {"BYN": "Br", "EUR": "\u20ac", "RUB": "\u20bd"}

# цветовые полосы флагов: (цвет, начало, конец) по высоте
_FLAGS = {
    "Беларусь": [((210, 47, 2), 0.0, 0.62), ((0, 128, 85), 0.62, 1.0)],
    "Польша": [((255, 255, 255), 0.0, 0.5), ((220, 20, 56), 0.5, 1.0)],
    "Литва": [((252, 185, 19), 0.0, 1 / 3), ((0, 106, 68), 1 / 3, 2 / 3),
              ((193, 39, 45), 2 / 3, 1.0)],
    "Латвия": [((158, 48, 57), 0.0, 0.4), ((245, 245, 245), 0.4, 0.6),
               ((158, 48, 57), 0.6, 1.0)],
    "Россия": [((255, 255, 255), 0.0, 1 / 3), ((0, 57, 166), 1 / 3, 2 / 3),
               ((213, 43, 30), 2 / 3, 1.0)],
}


def _get(url):
    resp = requests.get(url, headers=_UA, timeout=config.HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.text


def _txt(html):
    t = _html.unescape(re.sub(r"<[^>]+>", " ", html))
    return re.sub(r"\s+", " ", t)


def _num(s):
    return float(s.replace(",", "."))


# ---------------- country fetchers: dict или None ----------------

def _pl():
    t = _txt(_get(config.FUEL_PL_URL))
    rows = re.findall(r"(20\d\d-\d\d-\d\d)((?:\s+\d+,\d+){3,4})", t)
    if not rows:
        return None
    d, vals = rows[0]          # таблица от новых к старым
    v = vals.split()
    pb95 = _num(v[1]) if len(v) >= 2 else _num(v[0])
    on = _num(v[2]) if len(v) >= 3 else _num(v[1])
    lpg = _num(v[3]) if len(v) >= 4 else None
    dlt = None
    if len(rows) > 1:
        pv = rows[1][1].split()
        p95p = _num(pv[1]) if len(pv) >= 2 else _num(pv[0])
        dlt = pb95 - p95p
    return {"pb95": pb95, "dt": on, "lpg": lpg, "dlt": dlt, "date": d}


def _lt_sig_pct(tok):
    """-1 / +1 / 0 по стрелке в токене рядом с процентом."""
    for ch in tok or "":
        o = ord(ch)
        if o in (0x25BC, 0x25B8, 0x2193) or ch in "v↓":
            return -1.0
        if o in (0x25B2, 0x25B6, 0x2191) or ch == "↑":
            return 1.0
    return 0.0


def _lt_dlt(cur, sign, pct):
    if not pct or not sign:
        return 0.0
    return cur - cur / (1.0 + sign * pct / 100.0)


def _lt():
    t = _txt(_get(config.FUEL_LT_URL))
    i = t.find("Vidutin")
    seg = t[i:i + 500] if i >= 0 else t[:500]
    pat = r"{}\s+([\d.]+)\s*€/l\s*([^\d%]{{0,4}})([\d.,]+)%"
    m95 = re.search(pat.format("Benzinas 95"), seg)
    md = re.search(pat.format("Dyzelinas"), seg)
    if not (m95 and md):
        return None
    mlpg = re.search(pat.format(r"Dujos \(LPG\)"), seg)
    mdte = re.search(r"Atnaujinta:\s*(20\d\d-\d\d-\d\d)", seg)
    c95 = float(m95.group(1))
    dlt = _lt_dlt(c95, _lt_sig_pct(m95.group(2)), _num(m95.group(3)))
    out = {"pb95": c95, "dt": float(md.group(1)), "dlt": dlt,
           "lpg": float(mlpg.group(1)) if mlpg else None,
           "date": mdte.group(1) if mdte else ""}
    return out


def _lv():
    t = _txt(_get(config.FUEL_LV_URL))
    m95 = re.search(r"95\.markas benz.*?cena[^€]*€\s?([\d.,]+)\s*"
                    r"([+-][\d.,]+)\s*€\s*ned", t, re.I)
    dlt = None
    if m95:
        p95 = _num(m95.group(1))
        dlt = _num(m95.group(2))
    else:
        m95 = re.search(r"95\.markas benz.*?cena[^€]*€\s?([\d.,]+)", t, re.I)
        if not m95:
            return None
        p95 = _num(m95.group(1))
    md = re.search(r"Dīzeļdegvielas cena[^€]*€\s?([\d.,]+)", t, re.I)
    if not md:
        md = re.search(r"D\w*degvielas \w* ?cena[^€]*€\s?([\d.,]+)", t, re.I)
    if not md:
        return None
    plpg = None
    j = t.lower().find("gāzes cena")
    if j >= 0:
        mlpg = re.search(r"€\s?([\d.,]+)", t[j:j + 160])
        if mlpg:
            plpg = _num(mlpg.group(1))
    return {"pb95": p95, "dt": _num(md.group(1)), "lpg": plpg,
            "dlt": dlt, "date": ""}


def _ru():
    t = _txt(_get(config.FUEL_RU_URL))
    m95 = re.search(r"АИ-95\s*Сейчас\s*([\d,]+)\s*р", t)
    md = re.search(r"Дизельное топливо\s*Сейчас\s*([\d,]+)\s*р", t)
    if not (m95 and md):
        return None
    return {"pb95": _num(m95.group(1)), "dt": _num(md.group(1)),
            "lpg": None, "dlt": None, "date": ""}


def _by():
    t = _txt(_get(config.KRAMBA_FUEL_URL))
    m = re.search(r"На (\d\d\.\d\d\.\d{4}):.*?АИ-95\D{0,15}(\d+,\d+).*?"
                  r"дизел\D{0,20}(\d+,\d+)", t)
    if not m:
        return None
    mlpg = re.search(r"Газ \(ЛПГ\)\s*(\d+,\d+)", t)
    dlt = None
    mdelta = re.search(r"АИ-95[-\w]*\s+\d+,\d{2}\s+\$\d+[.,]\d+\s+₽\d+\s+"
                       r"([+-]?\d+(?:,\d+)?)\s+[+-]?\d+,\d+", t)
    if mdelta:
        dlt = _num(mdelta.group(1).lstrip("+"))
    return {"pb95": _num(m.group(2)), "dt": _num(m.group(3)),
            "lpg": _num(mlpg.group(1)) if mlpg else None,
            "dlt": dlt, "date": m.group(1)}


def _try(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return None


def fetch_fuel(fx=None):
    """fx: dict(eur_byn, pln_byn, rub_byn) — BYN за 1 ед. (курсы НБРБ).

    Все цены пересчитываем в EUR; Δ и LPG — если их даёт источник.
    """
    out = {"src": config.FUEL_SOURCE}
    pl, lt, lv, ru, by = (_try(f) for f in (_pl, _lt, _lv, _ru, _by))
    eur_byn = fx.get("eur_byn") if fx else None
    pln_byn = fx.get("pln_byn") if fx else None
    rub_byn = fx.get("rub_byn") if fx else None

    def to_eur(v, cur):
        if v is None or not eur_byn or cur == "EUR":
            return v
        if cur == "BYN":
            return v / eur_byn
        if cur == "PLN" and pln_byn:
            return v * (pln_byn / eur_byn)
        if cur == "RUB" and rub_byn:
            return v * (rub_byn / eur_byn)
        return v

    raw = (("Беларусь", by, "BYN"),
           ("Польша", pl, "PLN"),
           ("Литва", lt, "EUR"),
           ("Латвия", lv, "EUR"),
           ("Россия", ru, "RUB"))
    rows = []
    for name, src, cur in raw:
        if not src:
            continue
        rows.append((name,
                     to_eur(src["pb95"], cur),
                     to_eur(src["dt"], cur),
                     to_eur(src.get("lpg"), cur),
                     to_eur(src.get("dlt"), cur),
                     src.get("date", "")))
    if not rows:
        raise RuntimeError("все источники топлива недоступны")
    out["rows"] = rows
    return out


# ---------------- rendering ----------------

_ROW_H = 66


def _flag(d, name, x, y, w=42, h=28):
    bands = _FLAGS.get(name)
    if not bands:
        return
    for col, a, b in bands:
        y0 = y + round(h * a)
        y1 = y + round(h * b) - 1
        d.rectangle([x, y0, x + w, y1], fill=col)
    d.rectangle([x, y, x + w, y + h - 1], outline=BORDER)


def build_image(data, as_of, watermark_text, source):
    pal = theme.LIGHT
    W, M = 1080, 44
    rows = data["rows"]
    # x-колонки (правый край значения): 95, ДТ, LPG, Δ
    X95, XDT, XLPG, XDL = W - M - 436, W - M - 292, W - M - 164, W - M - 24
    H = _HDR + 62 + len(rows) * _ROW_H + 60 + 96 + 30
    img, d = canvas(W, H, pal)
    top_stripe(d, W)
    header(d, W, M, "ЦЕНЫ НА ТОПЛИВО",
           "Беларусь и соседи · средние цены на АЗС",
           as_of, pal)

    y = _HDR
    d.text((M, y + 12), "Страна", font=theme.font("bold", 24), fill=MUTED)
    for tx, xx in (("АИ-95", X95), ("ДТ", XDT), ("LPG", XLPG),
                   ("Δ 95", XDL)):
        d.text((xx, y + 12), tx, font=theme.font("bold", 24), fill=MUTED,
               anchor="ra")
    y += 52

    for name, p95, pdt, plpg, dlt, dt in rows:
        panel(d, (M, y, W - M, y + _ROW_H - 10), radius=14)
        _flag(d, name, M + 20, y + 16)
        d.text((M + 78, y + 14), name, font=theme.font("bold", 29),
               fill=TEAL if name == "Беларусь" else TEXT)
        if dt:
            dd = dt[8:10] + "." + dt[5:7] if dt.startswith("20") else dt[:5]
            d.text((M + 300, y + 21), "· " + dd,
                   font=theme.font("reg", 21), fill=MUTED)
        vals = ((p95, X95), (pdt, XDT), (plpg, XLPG))
        for val, xx in vals:
            txt = fmt_dec(val, 2) if val is not None else "—"
            d.text((xx, y + 13), txt, font=theme.font("bold", 30),
                   fill=TEXT, anchor="ra")
        if dlt is None:
            dtext, dcol = "—", MUTED
        elif abs(dlt) < 0.005:
            dtext, dcol = "0.00", MUTED
        elif dlt > 0:
            dtext, dcol = "+" + fmt_dec(dlt, 2), GREEN
        else:
            dtext, dcol = "\u2212" + fmt_dec(abs(dlt), 2), RED
        d.text((XDL, y + 13), dtext, font=theme.font("bold", 28), fill=dcol,
               anchor="ra")
        y += _ROW_H

    y += 10
    d.text((M, y), "Все цены в EUR за литр · Δ 95 — изменение к прошлому "
                  "значению источника",
           font=theme.font("ital", 22), fill=MUTED)
    watermark(img, watermark_text, pal)
    footer(d, W, M, y + 40, source, watermark_text, pal)
    return save_png(img)


def build_text(data, as_of, source):
    lines = ["⛽ <b>Цены на топливо: 95, ДТ и LPG</b> — "
             + as_of.strftime("%d.%m.%Y")]
    for name, p95, pdt, plpg, dlt, dt in data["rows"]:
        part = f"<b>{name}</b>: 95 — {fmt_dec(p95, 2)} € · " \
               f"ДТ — {fmt_dec(pdt, 2)} €"
        if plpg is not None:
            part += f" · LPG — {fmt_dec(plpg, 2)} €"
        if dlt is not None:
            sign = "+" if dlt > 0 else ""
            part += f" · Δ95 {sign}{fmt_dec(dlt, 2)}"
        lines.append(part)
    lines += ["", "Данные: " + source]
    return "\n".join(lines)
