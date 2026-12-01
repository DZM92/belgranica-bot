# -*- coding: utf-8 -*-
"""Одноразовые режимы для GitHub Actions (headless, без цикла).

    python cloud.py publish-due       # все слоты, наступившие за последний час
    python cloud.py publish <kind>    # принудительно: queue|rates|fuel|holidays
    python cloud.py poll              # один проход getUpdates; offset в poll_state.json
"""
import json
import logging
import sys
from pathlib import Path

import bot

BASE = Path(__file__).resolve().parent
POLL_STATE = BASE / "poll_state.json"
DUE_WINDOW = 5400  # секунд: слот считается актуальным 90 мин после наступления
# Для топлива/праздников окно меньше (55 мин), чтобы следующий cron-запуск
# (через ~65 мин) не опубликовал их повторно.
DUE_WINDOWS = {"queue": 5400, "rates": 5400, "fuel": 3300, "holidays": 3300}
ALLOWED_UPD = '["message","edited_message"]'


def setup_log():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stdout)


def cmd_publish(kind: str) -> int:
    info = bot.PUBLISHERS[kind]("gha-manual:" + kind)
    print("published:", kind, info)
    return 0


def cmd_publish_due() -> int:
    now = bot.minsk_now()
    due = []
    for t, kind in bot.slot_candidates(now, days_ahead=0):
        age = (now - t).total_seconds()
        if 0 <= age <= DUE_WINDOWS.get(kind, DUE_WINDOW) and kind not in due:
            due.append(kind)
    if not due:
        print("нет наступивших слотов на", now.strftime("%d.%m %H:%M"))
        return 0
    rc = 0
    for kind in due:
        try:
            info = bot.PUBLISHERS[kind]("gha:" + kind)
            print("published:", kind, info)
        except Exception as e:  # noqa: BLE001
            print("FAILED:", kind, repr(e))
            rc = 1
    return rc


def cmd_poll() -> int:
    try:
        st = json.loads(POLL_STATE.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        st = {}
    if not st.get("offset"):
        # первый запуск: пропустить накопленную историю, запомнить хвост
        res = bot.tg("getUpdates", {"offset": -1, "timeout": 0,
                                    "allowed_updates": ALLOWED_UPD}, timeout=30)
        offset = res[-1]["update_id"] + 1 if res else 1
        POLL_STATE.write_text(json.dumps({"offset": offset}), "utf-8")
        print("bootstrap, offset ->", offset)
        return 0
    offset = int(st["offset"])
    res = bot.tg("getUpdates", {"offset": offset, "timeout": 0,
                                "allowed_updates": ALLOWED_UPD}, timeout=30)
    handled = 0
    for up in res:
        offset = max(offset, up["update_id"] + 1)
        try:
            bot.handle_update(up)
            handled += 1
        except Exception as e:  # noqa: BLE001
            print("handler error:", repr(e))
    POLL_STATE.write_text(json.dumps({"offset": offset}), "utf-8")
    print("poll: обработано", handled, ", offset ->", offset)
    return 0


def main(argv) -> int:
    setup_log()
    if not bot.config.BOT_TOKEN:
        print("НЕТ ТОКЕНА: задай secret BELGRANICA_BOT_TOKEN (или secrets_local.py)")
        return 2
    cmd = argv[1] if len(argv) > 1 else "publish-due"
    if cmd == "publish-due":
        return cmd_publish_due()
    if cmd == "poll":
        return cmd_poll()
    if cmd == "publish" and len(argv) > 2 and argv[2] in bot.PUBLISHERS:
        return cmd_publish(argv[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
