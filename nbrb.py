# -*- coding: utf-8 -*-
"""Курсы Нацбанка РБ (НБРБ) к белорусскому рублю: данные + светлая инфографика.

Источник: api.nbrb.by (официальный). Пост идёт сразу после польских курсов в 15:00.
"""
from datetime import date, timedelta

import requests

import config
import theme
from theme import (BORDER, GREEN, MUTED, PANEL, RED, TEXT, canvas, fmt_dec,
                   footer, header, panel, save_png, top_stripe, watermark)

_UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")}

# код, подпись, «за сколько единиц» показываем (1 или 100)
CURS = [
    ("USD", "Доллар США", 1),
    ("EUR", "Евро", 1),
    ("PLN", "Злотый", 1),
    ("RUB", "Российский рубль", 100),
    ("CNY", "Юань", 1),
]
_HDR, _ROW, _PAD, _GAP, _FOOT = 178, 88, 26, 14, 96
_GREEN_T = (255, 255, 255)


def _map(session, url):
    r = session.get(url, headers=_UA, timeout=config.HTTP_TIMEOUT)
    r.raise_for_status()
    js = r.json()
    arr = js if isinstance(js, list) else js.get("ExchangeRates", [])
    out = {}
    for x in arr:
        ab, rate = x.get("Cur_Abbreviation"), x.get("Cur_OfficialRate")
        sc = x.get("Cur_Scale") or 1
        if ab and rate:
            out[ab] = float(rate) / float(sc)   # BYN за 1 единицу
    return out


def fetch_nbrb():
    s = requests.Session()
    today = _map(s, config.NBRB_RATES_URL)
    if "USD" not in today:
        raise RuntimeError("НБРБ: пустой ответ")
    prev = {}
    for back in (1, 2, 3):
        d = (date.today() - timedelta(days=back)).isoformat()
        try:
            prev = _map(s, config.NBRB_PREV_URL.format(date=d))
            if prev:
                break
        except Exception:
            prev = {}
    rows = []
    for ab, name, per in CURS:
        v1 = today.get(ab)
        if v1 is None:
            continue
        p1 = prev.get(ab)
        chg = ((v1 - p1) / p1 * 100.0) if p1 else None
        rows.append((ab, name, v1 * per, chg))
    return {"rows": rows, "src": config.NBRB_SOURCE}


def build_image(rows, as_of, watermark_text, source):
    W, M = 1080, 44
    H = _HDR + _PAD + len(rows) * (_ROW + _GAP) - _GAP + _PAD + _FOOT
    pal = theme.LIGHT
    img, d = canvas(W, H, pal)
    top_stripe(d, W)
    header(d, W, M, "КУРСЫ НАЦБАНКА РБ",
           "официальные курсы к белорусскому рублю", as_of, pal)
    y = _HDR
    for ab, name, v, chg in rows:
        panel(d, (M, y, W - M, y + _ROW), radius=18, fill=PANEL, outline=BORDER,
              width=2)
        d.text((M + _PAD, y + 18), name, font=theme.font("bold", 34), fill=TEXT)
        unit_lbl = "за 100 RUB" if ab == "RUB" else f"за 1 {ab}"
        d.text((M + _PAD, y + 54), unit_lbl,
               font=theme.font("reg", 22), fill=MUTED)
        # дельта-пилюля
        if chg is None:
            ds, dc = "—", MUTED
        else:
            ds, dc = (f"{'▲' if chg > 0 else '▼'} {fmt_dec(abs(chg), 2)}%",
                      RED if chg > 0 else GREEN)
        f = theme.font("bold", 26)
        pw = d.textlength(ds, font=f) + 28
        pxr, pyc = W - M - 250, y + _ROW // 2
        d.rounded_rectangle((pxr - pw, pyc - 19, pxr, pyc + 19), radius=17,
                            fill=dc)
        d.text((pxr - pw / 2, pyc - 1), ds, font=f, fill=(255, 255, 255),
               anchor="mm")
        # значение
        d.text((W - M - _PAD, y + _ROW // 2 - 12), fmt_dec(v, 4),
               font=theme.font("bold", 46), fill=TEXT, anchor="ra")
        d.text((W - M - _PAD, y + _ROW // 2 + 24), "BYN",
               font=theme.font("reg", 24), fill=MUTED, anchor="ra")
        y += _ROW + _GAP
    footer(d, W, M, y + 6, source, watermark_text, pal)
    watermark(img, watermark_text, pal)
    return save_png(img)


def build_text(rows, as_of, source):
    em = {"USD": "💵", "EUR": "🇪🇺", "PLN": "🇵🇱", "RUB": "🎪", "CNY": "🇨🇳"}
    ln = [f"🏦 <b>Курсы Нацбанка РБ</b> — {as_of.strftime('%d.%m.%Y')}", ""]
    for ab, name, v, chg in rows:
        unit = "за 100" if ab == "RUB" else "за 1"
        arr = "" if chg is None else \
            f" {'🔺' if chg > 0 else '🔻'} {fmt_dec(abs(chg), 2)}%"
        ln.append(f"{em.get(ab, '▫️')} {name} ({unit}): "
                  f"<b>{fmt_dec(v, 4)}</b> BYN{arr}")
    ln += ["", f"Данные: {source}"]
    return "\n".join(ln)