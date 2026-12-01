# -*- coding: utf-8 -*-
"""
Telegram-бот «Belgranica Queue Bot»

Публикации в канал t.me/belgranica (время минское):
  • 06:00, 12:00, 18:00 и 00:00 — инфографика очередей в зонах ожидания
    на границе РБ (утром/днём светлая тема, вечером/ночью — тёмная);
  • 15:00 — инфографика курсов: EUR/PLN и USD/PLN (NBP), кросс EUR/USD,
    биткойн (Coinbase/Binance), золото (NBP zł/г + gold-api $/унц);
  • раз в 2 недели по понедельникам в 11:00 — топливо (РБ и соседи).

Команды боту: /now — очередь сейчас; /kursy — курсы сейчас;
/status — состояние; /help — справка.
"""
import json
import logging
import logging.handlers
import socket
import sys
import threading
import time
from datetime import datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import config
import queue_render
import rates as rates_mod
import rates_render
import nbrb
import fuel
import holidays

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "state.json"
LOG_FILE = BASE_DIR / "bot.log"
TZ = ZoneInfo(config.TIMEZONE)
TG_API = f"https://api.telegram.org/bot{config.BOT_TOKEN}/"

log = logging.getLogger("belgranica")
send_lock = threading.Lock()


# ------------------------------------------------------------------ state
def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_state(st: dict) -> None:
    try:
        cutoff = (datetime.now(TZ) - timedelta(days=14)).date().isoformat()
        sent = st.get("sent", {})
        st["sent"] = {k: v for k, v in sent.items() if v and v >= cutoff}
        STATE_FILE.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
    except OSError as e:
        log.warning("state save failed: %s", e)


# ------------------------------------------------------------------ telegram
def tg(method: str, payload: dict | None = None, files: dict | None = None,
       timeout: int | None = None, retries: int = 3):
    """Вызов Telegram Bot API с повторами; возвращает result либо бросает."""
    url = TG_API + method
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(url, data=payload or {}, files=files,
                              timeout=timeout or config.HTTP_TIMEOUT)
            js = r.json()
            if r.status_code == 429:
                wait = int(js.get("parameters", {}).get("retry_after", 5)) + 1
                log.warning("TG 429, retry in %ss", wait)
                time.sleep(wait)
                continue
            if js.get("ok"):
                return js["result"]
            last_err = RuntimeError(f"{method}: {js.get('description')}")
            if r.status_code in (400, 401, 403):
                raise last_err
        except (requests.ConnectionError, requests.Timeout, ValueError) as e:
            last_err = e
        time.sleep(min(2 * attempt, 10))
    raise RuntimeError(f"tg({method}) failed: {last_err}")


def minsk_now() -> datetime:
    return datetime.now(TZ)


# ------------------------------------------------------------------ fetch
def fetch_zones() -> list:
    last = None
    for attempt in range(1, config.FETCH_RETRIES + 1):
        try:
            r = requests.get(config.DATA_URL,
                             params={"token": config.DATA_TOKEN},
                             headers=config.DATA_HEADERS,
                             timeout=config.HTTP_TIMEOUT)
            r.raise_for_status()
            zones = r.json().get("result") or []
            if not zones:
                raise ValueError("пустой список зон")
            return zones
        except Exception as e:  # noqa: BLE001
            last = e
            log.warning("fetch zones attempt %s failed: %s", attempt, e)
            time.sleep(config.FETCH_BACKOFF)
    raise RuntimeError(f"не удалось получить данные очередей: {last}")


# ------------------------------------------------------------------ publish
def _post_photo(png: bytes, caption: str, trigger: str, note: str) -> str:
    if len(caption) > 1020:
        caption = caption[:1000] + "…"
    try:
        res = tg("sendPhoto",
                 {"chat_id": config.CHAT_ID, "caption": caption,
                  "parse_mode": "HTML"},
                 files={"photo": ("infographic.png", png, "image/png")},
                 timeout=60)
    except Exception as e:  # noqa: BLE001
        log.error("sendPhoto failed (%s), fallback to text", e)
        res = tg("sendMessage", {"chat_id": config.CHAT_ID,
                                 "text": caption, "parse_mode": "HTML"})
    mid = res.get("message_id")
    log.info("published (%s): msg_id=%s %s, %d KB", trigger, mid, note,
             len(png) // 1024)
    return f"msg_id={mid}"


def send_summary(trigger: str = "schedule") -> str:
    with send_lock:
        as_of = minsk_now()
        # 06:00 и 12:00 — светлая тема; 18:00 и 00:00 — тёмная
        mode = "light" if 5 <= as_of.hour < 13 else "dark"
        zones = fetch_zones()
        png = queue_render.build_summary_image(
            zones, as_of, config.WATERMARK_TEXT, config.SOURCE_LABEL, mode=mode)
        caption = queue_render.build_text_summary(zones, as_of)
        caption += f"\n\nДанные: {config.SOURCE_LABEL} · {config.WATERMARK_TEXT}"
        return _post_photo(png, caption, trigger,
                           f"{len(zones)} zones, {mode}")


def send_rates(trigger: str = "schedule") -> str:
    with send_lock:
        as_of = minsk_now()
        r = rates_mod.fetch_rates()
        png = rates_render.build_rates_image(
            r, as_of, config.WATERMARK_TEXT, config.RATES_SOURCE)
        caption = rates_render.build_rates_text(r, as_of, config.WATERMARK_TEXT)
        info = _post_photo(png, caption, trigger, "rates")
    # НБРБ — отдельной карточкой сразу за польскими курсами
    try:
        with send_lock:
            nb = nbrb.fetch_nbrb()
            png2 = nbrb.build_image(nb["rows"], as_of, config.WATERMARK_TEXT,
                                    nb["src"])
            cap2 = nbrb.build_text(nb["rows"], as_of, nb["src"]) \
                + f"\n\n{config.WATERMARK_TEXT}"
            info += " + " + _post_photo(png2, cap2, trigger, "nbrb")
    except Exception as e:  # noqa: BLE001
        log.error("НБРБ не отправлено: %r", e)
    return info


def _fuel_fx():
    """Курсы НБРБ (BYN за 1 ед.) для пересчёта топлива в EUR."""
    try:
        m = nbrb._map(requests.Session(), config.NBRB_RATES_URL)
        return {"eur_byn": m.get("EUR"), "pln_byn": m.get("PLN"),
                "rub_byn": m.get("RUB")}
    except Exception as e:  # noqa: BLE001
        log.warning("курсы для топлива недоступны: %r", e)
        return None


def send_fuel(trigger: str = "schedule") -> str:
    with send_lock:
        as_of = minsk_now()
        data = fuel.fetch_fuel(fx=_fuel_fx())
        png = fuel.build_image(data, as_of, config.WATERMARK_TEXT, data["src"])
        caption = fuel.build_text(data, as_of, data["src"]) \
            + f"\n\n{config.WATERMARK_TEXT}"
        return _post_photo(png, caption, trigger, "fuel")


def send_holidays(trigger: str = "schedule") -> str:
    with send_lock:
        as_of = minsk_now()
        png = holidays.build_image(as_of, config.WATERMARK_TEXT)
        caption = holidays.build_text(as_of, config.WATERMARK_TEXT) \
            + f"\n\n{config.WATERMARK_TEXT}"
        return _post_photo(png, caption, trigger, "holidays")


PUBLISHERS = {"queue": send_summary, "rates": send_rates,
              "fuel": send_fuel, "holidays": send_holidays}


# ------------------------------------------------------------------ schedule
def slot_candidates(now: datetime, days_ahead: int = 2):
    out = []
    for day_off in range(days_ahead + 1):
        day = (now + timedelta(days=day_off)).date()
        for kind, hours in (("queue", config.QUEUE_HOURS),
                            ("rates", config.RATES_HOURS)):
            for h in hours:
                out.append((datetime.combine(day, dtime(h, config.SEND_MINUTE),
                                             tzinfo=TZ), kind))
        if (day.weekday() == config.FUEL_WEEKDAY
                and day.isocalendar()[1] % 2 == config.FUEL_WEEK_PARITY):
            out.append((datetime.combine(
                day, dtime(config.FUEL_HOUR, config.SEND_MINUTE),
                tzinfo=TZ), "fuel"))
        if day.weekday() == config.HOLIDAYS_WEEKDAY:
            out.append((datetime.combine(day, dtime(config.HOLIDAYS_HOUR, 0),
                                         tzinfo=TZ), "holidays"))
    return sorted(out)


def next_slot(now: datetime):
    for t, kind in slot_candidates(now):
        if t > now:
            return t, kind
    raise RuntimeError("нет будущих слотов")


GRACE = timedelta(hours=4)


def _slot_key(kind: str, t: datetime) -> str:
    return f"{kind}@{t.isoformat()}"


def catchup_and_log_next() -> None:
    """Публикует всё наступившее/пропущенное в пределах GRACE; логирует следующий слот."""
    now = minsk_now()
    st = load_state()
    for t, kind in slot_candidates(now, days_ahead=1):
        key = _slot_key(kind, t)
        if t > now or key in st.get("sent", {}):
            continue
        if now - t > GRACE:
            st.setdefault("sent", {})[key] = minsk_now().isoformat()
            save_state(st)
            log.warning("слот %s %s пропущен (опоздание > %s)", kind, t, GRACE)
            continue
        log.info("публикация %s (%s)", kind, t.strftime("%d.%m %H:%M"))
        ok = False
        try:
            PUBLISHERS[kind](f"schedule:{kind}")
            ok = True
        except Exception as e:  # noqa: BLE001
            log.error("публикация %s не удалась: %s", kind, e)
            time.sleep(60)
            try:
                PUBLISHERS[kind](f"schedule:{kind}:retry")
                ok = True
            except Exception as e2:  # noqa: BLE001
                log.error("повтор %s не удался: %s", kind, e2)
        st = load_state()
        st.setdefault("sent", {})[key] = minsk_now().isoformat()  # ok/fail - в логе
        st[f"last_{kind}"] = minsk_now().isoformat()
        save_state(st)
    nt, nk = next_slot(minsk_now())
    log.info("следующая публикация: %s — %s (через %.0f мин)", nk,
             nt.strftime("%d.%m.%Y %H:%M"),
             (nt - minsk_now()).total_seconds() / 60)


def scheduler_loop() -> None:
    log.info("планировщик (%s): очереди %s, курсы %s:00(+НБРБ), "
             "топливо пн раз в 2 нед. в %s:00, праздники по дню %s",
             config.TIMEZONE,
             "/".join(str(h).zfill(2) for h in config.QUEUE_HOURS),
             "/".join(str(h).zfill(2) for h in config.RATES_HOURS),
             config.FUEL_HOUR, config.HOLIDAYS_WEEKDAY)
    while True:
        catchup_and_log_next()
        target, _ = next_slot(minsk_now())
        while minsk_now() < target:
            time.sleep(min(max((target - minsk_now()).total_seconds(), 1), 30))


# ------------------------------------------------------------------ commands
HELP_TEXT = (
    "🤖 <b>Belgranica Queue Bot</b>\n\n"
    "📊 Очереди в зонах ожидания (mon.declarant.by) — "
    f"{', '.join(str(h).zfill(2) + ':00' for h in config.QUEUE_HOURS)} (Минск)\n"
    "💱 Злотый EUR/USD, кросс-курс, биткойн, золото — "
    f"{', '.join(str(h) + ':00' for h in config.RATES_HOURS)} (Минск), "
    "затем курсы НБРБ\n"
    "⛽ Топливо (РБ и соседи) — раз в 2 недели, по понедельникам в "
    f"{str(config.FUEL_HOUR).zfill(2)}:00 (Минск)\n"
    "🛒 Выходные/праздники магазинов Польши — по средам\n\n"
    "Команды:\n/now — очереди сейчас\n/kursy — курсы (PL+НБРБ) сейчас\n"
    "/paliwo — топливо сейчас\n/kalendarz — выходные Польши сейчас\n"
    "/status — состояние бота\n/help — эта справка")


def handle_update(up: dict) -> None:
    msg = up.get("message") or up.get("edited_message")
    if not msg:
        return
    uid = (msg.get("from") or {}).get("id")
    if uid not in config.ALLOWED_USER_IDS:   # приватный режим: чужие молча игнор
        return
    text = (msg.get("text") or "").strip().lower()
    if not text.startswith("/"):
        return
    chat_id = msg["chat"]["id"]
    log.info("команда %r в чате %s", text.split()[0], chat_id)
    cmd = text.split()[0].split("@")[0]
    if cmd in ("/start", "/help"):
        tg("sendMessage", {"chat_id": chat_id, "text": HELP_TEXT,
                           "parse_mode": "HTML"})
    elif cmd in ("/now", "/kursy", "/paliwo", "/kalendarz"):
        kind = {"/now": "queue", "/kursy": "rates",
                "/paliwo": "fuel", "/kalendarz": "holidays"}[cmd]
        try:
            tg("sendChatAction", {"chat_id": chat_id, "action": "upload_photo"})
            info = PUBLISHERS[kind](f"command:{cmd}")
            tg("sendMessage", {"chat_id": chat_id, "text": f"Готово ✅ ({info})"})
        except Exception as e:  # noqa: BLE001
            tg("sendMessage", {"chat_id": chat_id, "text": f"❌ Ошибка: {e}"})
    elif cmd == "/status":
        st = load_state()
        now = minsk_now()
        labels = {"queue": "очереди", "rates": "курсы", "fuel": "топливо",
                  "holidays": "календарь"}
        lines = ["✅ Бот работает."]
        for k, lab in labels.items():
            nt = next((t for t, kk in slot_candidates(now)
                       if t > now and kk == k), None)
            last = st.get("last_" + k, "—")
            lines.append(f"{lab}: след. {nt.strftime('%d.%m %H:%M') if nt else '—'}"
                         f" · посл. {str(last)[:16]}")
        tg("sendMessage", {"chat_id": chat_id, "text": "\n".join(lines)})
    else:
        tg("sendMessage", {"chat_id": chat_id, "text": "Не знаю такую команду. /help"})


def poller_loop() -> None:
    offset = 0
    while True:
        try:
            res = tg("getUpdates", {"timeout": 20, "offset": offset,
                                    "allowed_updates": '["message","edited_message"]'},
                     timeout=35, retries=10)
            for up in res:
                offset = max(offset, up["update_id"] + 1)
                try:
                    handle_update(up)
                except Exception as e:  # noqa: BLE001
                    log.error("update %s handler error: %s", up.get("update_id"), e)
        except Exception as e:  # noqa: BLE001
            log.warning("poller error: %s", e)
            time.sleep(5)


# ------------------------------------------------------------------ main
def main() -> int:
    fmt = "%(asctime)s %(levelname)s %(message)s"
    log.setLevel(logging.INFO)
    handlers = [logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=2_000_000,
                                                     backupCount=3, encoding="utf-8")]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    for h in handlers:
        h.setFormatter(logging.Formatter(fmt))
        log.addHandler(h)

    single = _lock_port()
    if single is None:
        print("Бот уже запущен (второй экземпляр не нужен).")
        return 1

    me = tg("getMe")
    log.info("бот: @%s id=%s | канал: %s", me["username"], me["id"],
             config.WATERMARK_TEXT)

    threading.Thread(target=poller_loop, daemon=True, name="poller").start()
    try:
        scheduler_loop()
    except KeyboardInterrupt:
        log.info("остановка (Ctrl+C)")
    return 0


def _lock_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47821))
        s.listen(1)  # watchdog проверяет живость бота через connect()
        return s
    except OSError:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
