# -*- coding: utf-8 -*-
"""Источники курсов для инфографики «Курсы и активы».

Основные: NBP (официальные средние курсы A-таблицы — те же цифры, что на
waluty.pl), Coinbase (BTC), gold-api.com (золото $/унция).
Страховочные: frankfurter.app, open.er-api.com, Binance.
"""
import datetime as _dt

import requests

import config

UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")}


def _get_json(url, retries=3, timeout=20):
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"{url}: {last}")


def _nbp_pair(code: str):
    """(mid_текущий, mid_предыдущий, дата) по таблице A NBP."""
    j = _get_json(config.NBP_RATE_URL.format(code=code))
    rates = j.get("rates") or []
    if not rates:
        raise ValueError("NBP: нет ставок")
    cur = rates[-1]
    prev = rates[-2] if len(rates) > 1 else None
    return cur["mid"], (prev or {}).get("mid"), cur.get("effectiveDate")


def _frankfurter_fallback():
    j = _get_json(config.FRANKFURTER_URL)
    r = j["rates"]
    return 1 / r["EUR"], 1 / r["USD"], j.get("date")


def _btc():
    usd = pln = None
    try:
        usd = float(_get_json(config.COINBASE_SPOT_URL.format(vsym="USD"))["data"]["amount"])
    except Exception:  # noqa: BLE001
        pass
    try:
        pln = float(_get_json(config.COINBASE_SPOT_URL.format(vsym="PLN"))["data"]["amount"])
    except Exception:  # noqa: BLE001
        pass
    chg = None
    try:
        j = _get_json(config.BINANCE_24H_URL)
        chg = float(j.get("priceChangePercent", 0))
        if usd is None:
            usd = float(j.get("lastPrice", 0)) or None
    except Exception:  # noqa: BLE001
        pass
    return usd, pln, chg


def _gold():
    """(zloty за 1 г, дата, % изменения) + (USD за унцию)."""
    pln_g = pln_prev = date = None
    try:
        arr = _get_json(config.NBP_GOLD_URL)
        arr = arr if isinstance(arr, list) else arr.get("result", [])
        cur = arr[-1]
        pln_g = float(cur.get("cena", cur.get("price")))
        date = cur.get("data", cur.get("date"))
        if len(arr) > 1:
            pln_prev = float(arr[-2].get("cena", arr[-2].get("price")))
    except Exception:  # noqa: BLE001
        pass
    usd_oz = None
    try:
        usd_oz = float(_get_json(config.GOLD_API_URL).get("price"))
    except Exception:  # noqa: BLE001
        pass
    chg = (pln_g - pln_prev) / pln_prev * 100 if pln_g and pln_prev else None
    return pln_g, date, chg, usd_oz


def _pct(cur, prev):
    if cur and prev:
        return (cur - prev) / prev * 100
    return None


def fetch_rates() -> dict:
    """Собирает все курсы; при недоступности NBP — страховочные источники."""
    eur_pln = usd_pln = eur_prev = usd_prev = nbp_date = None
    src_fx = "NBP"
    try:
        eur_pln, eur_prev, nbp_date = _nbp_pair("eur")
        usd_pln, usd_prev, _ = _nbp_pair("usd")
    except Exception:  # noqa: BLE001
        try:
            eur_pln, usd_pln, nbp_date = _frankfurter_fallback()
            src_fx = "Frankfurter/ECB"
        except Exception:  # noqa: BLE001
            j = _get_json(config.ERAPI_PLN_URL)
            r = j["rates"]
            eur_pln, usd_pln = 1 / r["EUR"], 1 / r["USD"]
            nbp_date = (_dt.date.today() - _dt.timedelta(days=1)).isoformat()
            src_fx = "exchangerate-api"

    btc_usd, btc_pln, btc_chg = _btc()
    gold_pln_g, gold_date, gold_chg, gold_usd_oz = _gold()
    # доп. варианты, если чего-то не хватает
    if btc_pln is None and btc_usd and usd_pln:
        btc_pln = btc_usd * usd_pln
    if gold_usd_oz is None and gold_pln_g and usd_pln:
        gold_usd_oz = gold_pln_g * 31.1034768 / usd_pln

    if eur_pln is None or usd_pln is None:
        raise RuntimeError("не удалось получить курсы злотого ни из одного источника")

    return {
        "eur_pln": eur_pln, "usd_pln": usd_pln,
        "eur_chg": _pct(eur_pln, eur_prev), "usd_chg": _pct(usd_pln, usd_prev),
        "cross": eur_pln / usd_pln,
        "fx_date": nbp_date, "fx_src": src_fx,
        "btc_usd": btc_usd, "btc_pln": btc_pln, "btc_chg": btc_chg,
        "gold_pln_g": gold_pln_g, "gold_date": gold_date, "gold_chg": gold_chg,
        "gold_usd_oz": gold_usd_oz,
    }
