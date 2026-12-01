# -*- coding: utf-8 -*-
"""Цены топлива: национальные источники, макет «карточки РБ + полосы».

Беларусь  kramba.by        BYN (карточки 92/95/98/ДТ/ГПГ)
Польша    e-petrol.pl      PLN -> EUR (кросс через курсы НБРБ/NBP)
Литва     pigiausidegalai.lt  EUR (LEA)
Латвия    auto-abc.lv      EUR
Россия    petrolplus.ru    RUB -> EUR (курсы НБРБ)
В подписи источника kramba не указываем — только зарубежные.
"""
import html as _html
import re

import requests

import config
import theme
from theme import (BLUE, BORDER, MUTED, RED, TEAL, TEXT, canvas, fmt_dec,
                   footer, header, panel, save_png, top_stripe, watermark)

_UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/131.0.0.0 Safari/537.36")}

_HDR = 178
_GREY = (113, 128, 150)
_TRACK = (225, 232, 240)


def _get(url):
    resp = requests.get(url, headers=_UA, timeout=config.HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.text


def _txt(page_html):
    t = _html.unescape(re.sub(r"<[^>]+>", " ", page_html))
    return re.sub(r"\s+", " ", t)


def _num(s):
    return float(str(s).replace(",", "."))


# ---------------- fetchers: dict(pb95, dt, date[, lpg, p92, p98]) ------------

def _pl():
    t = _txt(_get(config.FUEL_PL_URL))
    rows = re.findall(r"(20\d\d-\d\d-\d\d)((?:\s+\d+,\d+){3,4})", t)
    if not rows:
        return None
    d, vals = rows[0]
    v = vals.split()
    return {"pb95": _num(v[1]) if len(v) >= 2 else _num(v[0]),
            "dt": _num(v[2]) if len(v) >= 3 else None, "date": d}


def _lt():
    t = _txt(_get(config.FUEL_LT_URL))
    i = t.find("Vidutin")
    seg = t[i:i + 500] if i >= 0 else t[:500]
    m95 = re.search(r"Benzinas 95\s+([\d.]+)", seg)
    md = re.search(r"Dyzelinas\s+([\d.]+)", seg)
    mdte = re.search(r"Atnaujinta:\s*(20\d\d-\d\d-\d\d)", seg)
    if not (m95 and md):
        return None
    return {"pb95": float(m95.group(1)), "dt": float(md.group(1)),
            "date": mdte.group(1) if mdte else ""}


def _lv():
    t = _txt(_get(config.FUEL_LV_URL))
    m95 = re.search(r"95\.markas benz.*?cena[^€]*€\s?([\d.,]+)", t, re.I)
    md = re.search(r"Dīzeļdegvielas cena[^€]*€\s?([\d.,]+)", t, re.I)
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
    t = _txt(_get(config.KRAMBA_FUEL_URL))

    def cell(pat):
        m = re.search(pat, t)
        return _num(m.group(1)) if m else None

    out = {"p92": cell(r"АИ-92[-\w]*\s+(\d+,\d+)\s+\$"),
           "p95": cell(r"АИ-95[-\w]*\s+(\d+,\d+)\s+\$"),
           "p98": cell(r"АИ-98[-\w]*\s+(\d+,\d+)\s+\$"),
           "dt": cell(r"ДТ[-\w]*[^\d]{0,12}?(\d+,\d+)\s+\$"),
           "lpg": cell(r"Газ \(ЛПГ\)\s+(\d+,\d+)")}
    mdte = re.search(r"На (\d\d\.\d\d\.\d{4}):", t)
    out["date"] = mdte.group(1) if mdte else ""
    if out["p95"] is None or out["dt"] is None:
        m = re.search(r"На (\d\d\.\d\d\.\d{4}):.*?АИ-95\D{0,15}(\d+,\d+)"
                      r".*?дизел\D{0,20}(\d+,\d+)", t)
        if not m:
            return None
        out["p95"] = _num(m.group(2))
        out["dt"] = _num(m.group(3))
        out["date"] = out["date"] or m.group(1)
    out["pb95"] = out["p95"]
    return out


def _try(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return None


def fetch_fuel(fx=None):
    """fx: dict(eur_byn, pln_byn, rub_byn) — BYN за 1 ед. по курсам НБРБ."""
    out = {"src": config.FUEL_SOURCE}
    pl, lt, lv, ru, by = (_try(f) for f in (_pl, _lt, _lv, _ru, _by))
    eur_byn = fx.get("eur_byn") if fx else None
    pln_byn = fx.get("pln_byn") if fx else None
    rub_byn = fx.get("rub_byn") if fx else None

    def to_eur(v, cur):
        if v is None or not eur_byn:
            return None
        if cur == "EUR":
            return v
        if cur == "BYN":
            return v / eur_byn
        if cur == "PLN" and pln_byn:
            return v * (pln_byn / eur_byn)
        if cur == "RUB" and rub_byn:
            return v * (rub_byn / eur_byn)
        return None

    out["by"] = by
    rows = []
    for name, src, cur in (("Польша", pl, "PLN"), ("Литва", lt, "EUR"),
                           ("Латвия", lv, "EUR"), ("Россия", ru, "RUB")):
        if not src:
            continue
        rows.append((name, to_eur(src["pb95"], cur), to_eur(src["dt"], cur)))
    if by and by.get("p95"):
        rows.append(("Беларусь", to_eur(by["p95"], "BYN"),
                     to_eur(by["dt"], "BYN")))
    rows = [r for r in rows if r[1] is not None]
    if not rows:
        raise RuntimeError("все источники топлива недоступны")
    rows.sort(key=lambda r: -r[1])
    out["rows"] = rows
    return out


# ---------------- rendering ----------------

_CARD_H = 104
_GAP = 16


# цветовые полосы флагов: список (цвет, начало, конец) по высоте
_FLAGS = {
    "Польша": [((255, 255, 255), 0.0, 0.5), ((220, 20, 56), 0.5, 1.0)],
    "Литва": [((252, 185, 19), 0.0, 1 / 3), ((0, 106, 68), 1 / 3, 2 / 3),
              ((193, 39, 45), 2 / 3, 1.0)],
    "Латвия": [((158, 48, 57), 0.0, 0.4), ((245, 245, 245), 0.4, 0.6),
               ((158, 48, 57), 0.6, 1.0)],
    "Россия": [((255, 255, 255), 0.0, 1 / 3), ((0, 57, 166), 1 / 3, 2 / 3),
               ((213, 43, 30), 2 / 3, 1.0)],
    "Беларусь": [((210, 47, 2), 0.0, 0.62), ((0, 128, 85), 0.62, 1.0)],
}


def _flag(d, name, x, y, w=40, h=26):
    bands = _FLAGS.get(name)
    if not bands:
        return
    for col, a, b in bands:
        y0 = y + round(h * a)
        y1 = y + round(h * b) - 1
        d.rectangle([x, y0, x + w, y1], fill=col)
    d.rectangle([x, y, x + w, y + h - 1], outline=BORDER)


def _bar_row(d, y, name, p95, pdt, max95, maxdt, cols):
    t1x, l1x, t2x, l2x = cols
    tw = 230
    byrow = name == "Беларусь"
    _flag(d, name, 44, y + 5)
    d.text((96, y), name, font=theme.font("bold", 28),
           fill=TEAL if byrow else TEXT)
    for tx, lx, val, mx in ((t1x, l1x, p95, max95), (t2x, l2x, pdt, maxdt)):
        panel(d, (tx, y + 6, tx + tw, y + 26), radius=10, fill=_TRACK,
              outline=None)
        if val is not None and val > 0:
            bw = max(16, int(tw * min(1.0, val / mx)))
            col = TEAL if byrow else (BLUE if name == "Польша" else _GREY)
            panel(d, (tx, y + 6, tx + bw, y + 26), radius=10, fill=col,
                  outline=None)
        txt = fmt_dec(val, 2) if val is not None else "—"
        d.text((lx, y), txt, font=theme.font("bold", 28),
               fill=TEAL if byrow else TEXT, anchor="ra")


def build_image(data, as_of, watermark_text, source):
    pal = theme.LIGHT
    W, M = 1080, 44
    rows = data["rows"]
    by = data.get("by") or {}
    H = _HDR + 780
    img, d = canvas(W, H, pal)
    top_stripe(d, W)
    header(d, W, M, "ТОПЛИВО", "цены на АЗС · Беларусь и соседи", as_of, pal)

    y = _HDR + 6
    d.text((M, y), "Беларусь, BYN за литр", font=theme.font("bold", 30),
           fill=TEXT)
    y += 46
    cw = (W - 2 * M - 2 * _GAP) // 3
    cards = [("АИ-92", by.get("p92")), ("АИ-95", by.get("p95")),
             ("АИ-98", by.get("p98")), ("ДТ", by.get("dt")),
             ("ГПГ (пропан)", by.get("lpg"))]
    for k, (lab, val) in enumerate(cards):
        cx = M + (k % 3) * (cw + _GAP)
        cy = y + (k // 3) * (_CARD_H + _GAP)
        panel(d, (cx, cy, cx + cw, cy + _CARD_H), radius=16)
        d.text((cx + 18, cy + 14), lab, font=theme.font("reg", 23),
               fill=MUTED)
        vtxt = fmt_dec(val, 2) if val is not None else "—"
        vf = theme.font("bold", 38)
        d.text((cx + 18, cy + 46), vtxt, font=vf, fill=TEXT)
        if val is not None:
            vw = d.textlength(vtxt, font=vf)
            d.text((cx + 26 + vw, cy + 66), "BYN/л",
                   font=theme.font("reg", 19), fill=MUTED)
    y += 2 * (_CARD_H + _GAP) + 18

    d.text((M, y), "АИ-95 и ДТ по странам, EUR за литр",
           font=theme.font("bold", 30), fill=TEXT)
    d.text((W - M, y + 6), "пересчёт по курсу НБРБ",
           font=theme.font("ital", 21), fill=MUTED, anchor="ra")
    y += 52
    cols = (258, 560, 628, 1012)
    d.text((cols[0], y), "АИ-95", font=theme.font("bold", 23), fill=MUTED)
    d.text((cols[2], y), "ДТ", font=theme.font("bold", 23), fill=MUTED)
    y += 36
    max95 = max(r[1] or 0 for r in rows) or 1.0
    maxdt = max((r[2] or 0) for r in rows) or 1.0
    for name, p95, pdt in rows:
        _bar_row(d, y, name, p95, pdt, max95, maxdt, cols)
        y += 46

    watermark(img, watermark_text, pal)
    footer(d, W, M, y + 26, source, watermark_text, pal)
    return save_png(img)


def build_text(data, as_of, source):
    lines = ["⛽ <b>Цены на топливо: АИ-95, дизель</b> — "
             + as_of.strftime("%d.%m.%Y")]
    by = data.get("by") or {}
    if by.get("p95"):
        seg = " · ".join(
            f"{lab} {fmt_dec(by[key], 2)}"
            for lab, key in (("92", "p92"), ("95", "p95"), ("98", "p98"),
                             ("ДТ", "dt"), ("ГПГ", "lpg"))
            if by.get(key) is not None)
        lines.append("Беларусь (BYN/л): " + seg)
    for name, p95, pdt in data["rows"]:
        dtxt = fmt_dec(pdt, 2) if pdt is not None else "—"
        lines.append(f"{name}: АИ-95 {fmt_dec(p95, 2)} € · ДТ {dtxt} €")
    lines += ["", "Источники: " + source]
    return "\n".join(lines)
