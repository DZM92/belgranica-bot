# -*- coding: utf-8 -*-
"""Конфигурация Telegram-бота мониторинга очередей на границе РБ.

Секреты берутся из переменных окружения (GitHub Actions → Secrets),
а локально — из файла secrets_local.py (не попадает в git).
"""
import os

# --- Telegram ---
# Токен: env BELGRANICA_BOT_TOKEN (облако) или secrets_local.py (дом).
BOT_TOKEN = os.environ.get("BELGRANICA_BOT_TOKEN", "")
# Приватный режим: команды исполняються только для этих user_id,
# остальные молча игнорируются. Узнать свой id: @userinfobot
ALLOWED_USER_IDS = {int(x) for x in os.environ.get(
    "BELGRANICA_ALLOWED_IDS", "5820025237").replace(" ", "").split(",") if x}
# Канал/чат «Граница» (t.me/belgranica). Bot уже администратор и может публиковать.
CHAT_ID = os.environ.get("BELGRANICA_CHAT_ID", "-1001427427102")

try:  # локальные секреты (файл в .gitignore, в репозиторий не попадает)
    import secrets_local as _sl
    BOT_TOKEN = BOT_TOKEN or getattr(_sl, "BOT_TOKEN", "")
except ImportError:
    pass

# --- Источник данных (электронная очередь зон ожидания) ---
# Тот же эндпоинт, который использует фронтенд https://mon.declarant.by/#/zone
DATA_URL = "https://belarusborder.by/info/checkpoint"
# Токен доступа встроен в публичный фронтенд. Если сайт его сменит — обновите здесь.
DATA_TOKEN = "bts47d5f-6420-4f74-8f78-42e8e4370cc4"
DATA_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
    "Referer": "https://mon.declarant.by/",
    "Connection": "keep-alive",
}

# --- Расписание (по Минску) ---
TIMEZONE = "Europe/Minsk"
SEND_MINUTE = 0
QUEUE_HOURS = (6, 12, 18, 0)  # инфографика очередей: раз в 6 часов
                              # 06:00/12:00 — светлая тема, 18:00/00:00 — тёмная
RATES_HOURS = (15,)           # инфографика курсов: 15:00
SEND_HOURS = QUEUE_HOURS      # совместимость

# --- Источники курсов (валютная инфографика) ---
# NBP — официальный курсовой столб A; те же средние значения, что показывает waluty.pl
NBP_RATE_URL = "https://api.nbp.pl/api/exchangerates/rates/a/{code}/last/2/?format=json"
NBP_GOLD_URL = "https://api.nbp.pl/api/cenyzlota/last/2/?format=json"   # zł za 1 g
COINBASE_SPOT_URL = "https://api.coinbase.com/v2/prices/BTC-{vsym}/spot"
BINANCE_24H_URL = "https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT"
GOLD_API_URL = "https://api.gold-api.com/price/XAU"                     # USD za uncję
# страховочные
FRANKFURTER_URL = "https://api.frankfurter.app/latest?base=PLN&symbols=EUR,USD"
ERAPI_PLN_URL = "https://open.er-api.com/v6/latest/PLN"
RATES_SOURCE = "NBP · Coinbase · gold-api.com"

# --- НБРБ (курсы Нацбанка РБ) — пост сразу после польских курсов ---
NBRB_RATES_URL = "https://api.nbrb.by/exrates/rates?periodicity=0"
NBRB_PREV_URL = "https://api.nbrb.by/exrates/rates?ondate={date}&periodicity=0"
NBRB_SOURCE = "nbrb.by"

# --- Топливо (раз в 2 недели, понедельник 11:00) ---
FUEL_WEEKDAY = 0              # 0=пн … 6=вс
FUEL_HOUR = 11
# Чётность ISO-недели: 0 = чётные недели (07.12.2026, 21.12.2026, ...),
# 1 = нечётные. Смени на 1, если график должен сдвинуться на неделю.
FUEL_WEEK_PARITY = 0
KRAMBA_FUEL_URL = "https://kramba.by/ceny-na-toplivo"   # Беларусь: данные АЗС (BYN)
FUEL_PL_URL = "https://www.e-petrol.pl/notowania/rynek-krajowy/ceny-stacje-paliw"  # PLN
FUEL_LT_URL = "https://www.pigiausidegalai.lt/"         # EUR (LEA)
FUEL_LV_URL = "https://www.auto-abc.lv/degvielas-cenas"  # EUR
FUEL_RU_URL = "https://www.petrolplus.ru/fuelindex/"    # RUB
FUEL_SOURCE = ("Польша: e-petrol.pl · Литва: pigiausidegalai.lt (LEA) · "
               "Латвия: auto-abc.lv · Россия: petrolplus.ru · "
               "Беларусь: kramba.by · EUR: НБРБ/NBP")

# --- Праздники/выходные Польши (среда) ---
HOLIDAYS_WEEKDAY = 2        # 0=пн … 2=ср
HOLIDAYS_HOUR = 17
# Торговые воскресенья (niedziele handlowe) по годам; источник: ustawa
# o ograniczeniu handlu + kalendarzswiat.pl/gofin. Правьте в начале года.
TRADING_SUNDAYS = {
    2026: ["2026-01-25", "2026-03-29", "2026-04-26", "2026-06-28",
           "2026-08-30", "2026-12-06", "2026-12-13", "2026-12-20"],
}

# --- Оформление ---
WATERMARK_TEXT = "t.me/belgranica"
SOURCE_LABEL = "mon.declarant.by"
OUTPUT_DIR_NAME = "reports"

# --- HTTP ---
HTTP_TIMEOUT = 25
FETCH_RETRIES = 4
FETCH_BACKOFF = 4  # секунд между попытками
