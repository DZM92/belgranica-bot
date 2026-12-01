# -*- coding: utf-8 -*-
"""Одноразовые режимы для GitHub Actions (headless, без цикла).

    python cloud.py publish-due       # все наступившие слоты (окна см. ниже)
    python cloud.py publish <kind>    # принудительно: queue|rates|fuel|holidays
    python cloud.py poll              # один проход getUpdates
    python cloud.py poll-live [min]   # long-poll цикл + коммит offset в git
"""
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

import bot

BASE = Path(__file__).resolve().parent
POLL_STATE = BASE / "poll_state.json"
PUB_STATE = BASE / "publish_state.json"
DUE_WINDOW = 5400
# Окна актуальности слота. Бесплатные cron GitHub запаздывают на 1-3 часа,
# поэтому окна широкие; двойных постов не будет: окно каждой рубрики меньше
# интервала до СЛЕДУЮЩЕГО cron (queue 5ч < 6ч, rates 170м < 185м,
# fuel/holidays 55м < 65м).
DUE_WINDOWS = {"queue": 18000, "rates": 10200, "fuel": 3300, "holidays": 3300}
ALLOWED_UPD = '["message","edited_message"]'


def setup_log():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stdout)


def _load_pub() -> dict:
    try:
        return json.loads(PUB_STATE.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_pub(st: dict) -> None:
    try:
        PUB_STATE.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
    except OSError:
        pass


def _slot_key(kind: str, now) -> str:
    """Ближайший слот рубрики, который уже наступил (для дедупликации)."""
    best = None
    for t, k in bot.slot_candidates(now, days_ahead=1):
        if k == kind and t <= now:
            best = t
    return best.strftime("%Y-%m-%dT%H:%M") if best else ""


def cmd_publish(kind: str) -> int:
    info = bot.PUBLISHERS[kind]("gha-manual:" + kind)
    key = _slot_key(kind, bot.minsk_now())
    if key:
        st = _load_pub()
        st[kind] = key
        _save_pub(st)
    print("published:", kind, info)
    return 0


def cmd_publish_due() -> int:
    now = bot.minsk_now()
    due = {}
    for t, kind in bot.slot_candidates(now, days_ahead=0):
        age = (now - t).total_seconds()
        win = DUE_WINDOWS.get(kind, DUE_WINDOW)
        if 0 <= age <= win and kind not in due:
            due[kind] = t
    st = _load_pub()
    rc = 0
    if not due:
        print("нет наступивших слотов на", now.strftime("%d.%m %H:%M"))
        return 0
    for kind, t in due.items():
        key = t.strftime("%Y-%m-%dT%H:%M")
        if st.get(kind) == key:
            print("уже опубликовано, пропуск:", kind, key)
            continue
        try:
            info = bot.PUBLISHERS[kind]("gha:" + kind)
            print("published:", kind, info)
            st[kind] = key
            _save_pub(st)
        except Exception as e:  # noqa: BLE001
            print("FAILED:", kind, repr(e))
            rc = 1
    return rc


# ---------------------------------------------------------------- poll

def _load_offset() -> int:
    try:
        return int(json.loads(POLL_STATE.read_text("utf-8"))["offset"])
    except Exception:  # noqa: BLE001
        return 0


def _save_offset(offset: int) -> None:
    try:
        POLL_STATE.write_text(json.dumps({"offset": offset}), "utf-8")
    except OSError:
        pass


def _git(*args):
    return subprocess.run(("git",) + args, cwd=str(BASE),
                          capture_output=True, text=True, timeout=120)


def _commit_push(msg: str = "poll offset [skip ci]") -> bool:
    """commit+push poll_state.json; тихо пропускает, если это не git-репа."""
    try:
        _git("config", "user.name", "belgranica-bot")
        _git("config", "user.email", "bot@users.noreply.github.com")
        _git("add", "-f", "poll_state.json")
        _git("add", "-f", "publish_state.json")
        if _git("diff", "--cached", "--quiet").returncode != 1:
            return False
        if _git("commit", "-m", msg).returncode != 0:
            return False
        for _ in range(3):
            if _git("push").returncode == 0:
                return True
            _git("pull", "--rebase", "origin", "main")
    except Exception as e:  # noqa: BLE001
        print("commit_push:", repr(e))
    return False


def _bootstrap_offset() -> int:
    res = bot.tg("getUpdates", {"offset": -1, "timeout": 0,
                                "allowed_updates": ALLOWED_UPD}, timeout=30)
    offset = res[-1]["update_id"] + 1 if res else 1
    _save_offset(offset)
    _commit_push("poll bootstrap [skip ci]")
    print("bootstrap, offset ->", offset)
    return offset


def cmd_poll() -> int:
    offset = _load_offset()
    if not offset:
        _bootstrap_offset()
        return 0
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
    _save_offset(offset)
    print("poll: обработано", handled, ", offset ->", offset)
    return 0


def cmd_poll_live(minutes: int) -> int:
    """Непрерывный long-poll + публикация наступивших слотов.

    Раз в ~4 минуты проверяет расписание и постит своё — так рубрики
    выходят, даже если отдельный publish-cron GitHub опоздал/пропал.
    Дедупликация: publish_state.json (коммитится в репозиторий).
    """
    end = time.monotonic() + minutes * 60
    offset = _load_offset() or _bootstrap_offset()
    print("poll-live: старт,", minutes, "мин, offset", offset)
    last_pub = 0.0
    while time.monotonic() < end:
        if time.monotonic() - last_pub > 240:
            last_pub = time.monotonic()
            try:
                cmd_publish_due()
            except Exception as e:  # noqa: BLE001
                print("publish-due error:", repr(e))
            _commit_push("poll-live state [skip ci]")
        try:
            res = bot.tg("getUpdates",
                         {"offset": offset, "timeout": 50,
                          "allowed_updates": ALLOWED_UPD}, timeout=65)
        except Exception as e:  # noqa: BLE001
            print("getUpdates error:", repr(e))
            time.sleep(15)
            continue
        if not res:
            continue
        n = 0
        for up in res:
            offset = max(offset, up["update_id"] + 1)
            try:
                bot.handle_update(up)
                n += 1
            except Exception as e:  # noqa: BLE001
                print("handler error:", repr(e))
        _save_offset(offset)
        _commit_push()
        print("обработано", n, ", offset ->", offset)
    _save_offset(offset)
    _commit_push("poll offset final [skip ci]")
    print("poll-live: завершение по таймауту")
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
    if cmd == "poll-live":
        mins = int(argv[2]) if len(argv) > 2 and argv[2].isdigit() else 330
        return cmd_poll_live(mins)
    if cmd == "publish" and len(argv) > 2 and argv[2] in bot.PUBLISHERS:
        return cmd_publish(argv[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
