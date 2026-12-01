# -*- coding: utf-8 -*-
"""Инфографика «Курсы злотого и активы» (светлая тема).

Показывает: EUR/PLN, USD/PLN (NBP), кросс EUR/USD, биткойн (USD и PLN),
золото (USD/унция и zł/грамм). Дельты ▲/▼ за последнее изменение котировки.
"""
import theme
from theme import (BLUE, GREEN, MUTED, ORANGE, RED, TEAL, TEXT, canvas,
                   fmt_dec, fmt_int, footer, header, panel, save_png,
                   top_stripe, watermark)

UP, DOWN = "▲", "▼"


def _dd(x):
    """Десятичная дробь только с 2 знаками (для %)."""
    return fmt_dec(abs(x), 2)


def _chg(d, x2=0):
    """(текст, цвет) стрелки изменения."""
    if d is None:
        return None, None
    arrow = UP if d > 0 else DOWN if d < 0 else "="
    color = RED if d > 0 else GREEN
    dec = x2 if abs(d) >= 100 else 2
    return f"{arrow} {_dd(d)}" if x2 == 0 else f"{arrow} {fmt_dec(abs(d), dec)}%", color


def build_rates_image(r: dict, as_of, watermark_text: str, source: str) -> bytes:
    W, M, gap = 1080, 44, 18
    header_h, big_h, card_h, footer_h = 178, 226, 124, 96
    H = (header_h + big_h + gap + 3 * (card_h + gap) + footer_h + M + 12)

    img, d = canvas(W, H)
    top_stripe(d, W)
    header(d, W, M, "КУРСЫ ВАЛЮТ И АКТИВОВ",
           "злотый · кросс-курс · биткойн · золото", as_of)

    def chg_pill(x_right, y_mid, chg, pct_digits=2):
        text, color = _chg(chg)
        if not text:
            return
        if pct_digits:
            text = f"{text}%"
        f = theme.font("bold", 26)
        w = d.textlength(text, font=f) + 28
        d.rounded_rectangle((x_right - w, y_mid - 19, x_right, y_mid + 19),
                            radius=17, fill=color)
        d.text((x_right - w / 2, y_mid - 1), text, font=f,
               fill=(255, 255, 255), anchor="mm")

    # ---- две большие карточки EUR / USD ----
    y0 = header_h
    cw = (W - 2 * M - gap) / 2
    _iso = r.get("fx_date") or ""
    fx_dt = _iso[8:10] + "." + _iso[5:7] if len(_iso) >= 10 else ""
    for i, (code, key, chg_key, sym) in enumerate([
            ("EUR", "eur_pln", "eur_chg", "€"),
            ("USD", "usd_pln", "usd_chg", "$")]):
        x = M + i * (cw + gap)
        panel(d, (x, y0, x + cw, y0 + big_h))
        d.text((x + 28, y0 + 22), f"1 {code}", font=theme.font("bold", 30), fill=MUTED)
        chg_pill(x + cw - 26, y0 + 36, r.get(chg_key))
        d.text((x + 28, y0 + 62), fmt_dec(r[key], 4),
               font=theme.font("bold", 76), fill=TEXT)
        d.text((x + 28 + d.textlength(fmt_dec(r[key], 4), font=theme.font("bold", 76)) + 12,
                y0 + 108), "zł", font=theme.font("bold", 38), fill=TEAL)
        inv = fmt_dec(1 / r[key], 4) if r.get(key) else "—"
        d.text((x + 28, y0 + 152), f"1 zł = {inv} {sym}",
               font=theme.font("reg", 26), fill=MUTED)
        d.text((x + 28, y0 + big_h - 38),
               f"{r.get('fx_src','NBP')} по состоянию на {fx_dt}",
               font=theme.font("reg", 24), fill=MUTED)

    # ---- три широкие строки: кросс, BTC, золото ----
    y = y0 + big_h + gap
    rows_data = []
    cross_txt = fmt_dec(r["cross"], 4) if r.get("cross") else "—"
    rows_data.append(("Евро / Доллар  ·  кросс-курс",
                      f"рассчитан по средним NBP ({r.get('fx_src','')})",
                      f"{cross_txt} $", BLUE, None, None))
    btc1 = fmt_int(r["btc_usd"]) + " $" if r.get("btc_usd") else "—"
    btc2 = (("≈ " + fmt_int(r["btc_pln"]) + " zł") if r.get("btc_pln") else "") + \
           ("   ·   " if r.get("btc_pln") and r.get("btc_chg") is not None else "") + \
           (f"24ч {UP if r.get('btc_chg',0)>0 else DOWN} {_dd(r['btc_chg'])}%"
            if r.get("btc_chg") is not None else "")
    rows_data.append(("Биткойн (BTC)", "Coinbase · Binance",
                      btc1, ORANGE, btc2, r.get("btc_chg")))
    g1 = (fmt_dec(r["gold_usd_oz"], 2) + " $ /унц.") if r.get("gold_usd_oz") else "—"
    _giso = r.get("gold_date") or ""
    gd = _giso[8:10] + "." + _giso[5:7] if len(_giso) >= 10 else ""
    g2 = ((fmt_dec(r["gold_pln_g"], 2) + " zł /г · NBP " + gd) if r.get("gold_pln_g") else "")
    rows_data.append(("Золото (XAU)", "NBP · gold-api.com",
                      g1, GREEN, g2, r.get("gold_chg")))

    for label, sub, val, color, sub2, chg in rows_data:
        panel(d, (M, y, W - M, y + card_h))
        d.ellipse((M + 26, y + 34, M + 50, y + 58), fill=color)
        d.text((M + 66, y + 24), label, font=theme.font("bold", 32), fill=TEXT)
        d.text((M + 66, y + 68), sub, font=theme.font("reg", 24), fill=MUTED)
        d.text((W - M - 26, y + 30 if sub2 else y + card_h // 2 - 10), val,
               font=theme.font("bold", 52), fill=TEXT, anchor="ra")
        if sub2:
            d.text((W - M - 26, y + card_h - 38), sub2,
                   font=theme.font("reg", 26), fill=MUTED, anchor="ra")
        y += card_h + gap

    footer(d, W, M, y + 6, source, watermark_text)
    watermark(img, watermark_text)
    return save_png(img)


def build_rates_text(r: dict, as_of, watermark_text: str) -> str:
    """HTML-подпись к вал. инфографике."""
    def arrow(chg):
        if chg is None:
            return ""
        return f" {'🔺' if chg > 0 else '🔻' if chg < 0 else '▪️'}{fmt_dec(abs(chg),2)}%"
    lines = [
        f"💱 <b>Курсы валют и активы</b> — {as_of.strftime('%d.%m.%Y %H:%M')} (Минск)",
        "",
        f"🇪🇺 1 EUR = <b>{fmt_dec(r['eur_pln'],4)}</b> zł{arrow(r.get('eur_chg'))}",
        f"🇺🇸 1 USD = <b>{fmt_dec(r['usd_pln'],4)}</b> zł{arrow(r.get('usd_chg'))}",
        f"💶 Кросс EUR/USD = <b>{fmt_dec(r['cross'],4)}</b>",
        "",
    ]
    if r.get("btc_usd"):
        lines.append(f"₿ Bitcoin: <b>{fmt_int(r['btc_usd'])} $</b>"
                     + (f" / {fmt_int(r['btc_pln'])} zł" if r.get("btc_pln") else "")
                     + arrow(r.get("btc_chg")))
    if r.get("gold_usd_oz"):
        lines.append(f"🥇 Золото: <b>{fmt_dec(r['gold_usd_oz'],2)} $/унц.</b>"
                     + (f" · {fmt_dec(r['gold_pln_g'],2)} zł/г" if r.get("gold_pln_g") else "")
                     + arrow(r.get("gold_chg")))
    # домен «некликабельный»: точка заменена на ONE DOT LEADER (U+2024),
    # Telegram не распознаёт такую строку как URL и не делает ссылку
    gold_src = "gold-api.com".replace(".", chr(0x2024))
    lines += ["", f"Источники: {r.get('fx_src','NBP')} · Coinbase · {gold_src}"]
    return "\n".join(lines)
