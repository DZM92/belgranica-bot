# -*- coding: utf-8 -*-
"""Генератор инфографики очередей на границе РБ.

Два режима оформления: mode="light" (утренний выпуск) и mode="dark"
(вечерний выпуск). Палитры — в theme.PALETTES.
"""
import html as _html

import theme


def _load_color(p, truck, car):
    v = truck if truck > 0 else car
    if v <= 30:
        return p["GREEN"]
    if v <= 120:
        return p["AMBER"]
    if v <= 400:
        return p["ORANGE"]
    return p["RED"]


def build_summary_image(zones: list, as_of, watermark_text: str,
                        source_label: str, mode: str = "light") -> bytes:
    """PNG-сводка очередей по зонам ожидания. as_of — aware datetime (Минск)."""
    p = theme.get(mode)
    fmt_int = theme.fmt_int
    font = theme.font
    W, M, gap = 1080, 44, 18
    rows = sorted(zones, key=lambda z: z.get("countTruck", 0), reverse=True)

    total_all = sum(z.get("countAll", 0) for z in zones)
    total_car = sum(z.get("countCar", 0) for z in zones)
    total_truck = sum(z.get("countTruck", 0) for z in zones)
    total_prio = sum(z.get("countPriority", 0) for z in zones)

    header_h, chips_h, legend_h = 178, 128, 96
    row_h, footer_h = 112, 96
    H = (header_h + chips_h + legend_h + gap * 3 +
         len(rows) * (row_h + gap) + footer_h + M)

    img, d = theme.canvas(W, H, p)
    theme.top_stripe(d, W)
    theme.header(d, W, M, "ОЧЕРЕДИ НА ГРАНИЦЕ РБ",
                 "Электронная очередь в зонах ожидания", as_of, p)

    # ---- суммарные плашки ----
    y0 = header_h
    chips = [("ВСЕГО ТС", fmt_int(total_all), p["TEAL"]),
             ("ГРУЗОВЫЕ", fmt_int(total_truck), p["BLUE"]),
             ("ЛЕГКОВЫЕ", fmt_int(total_car), p["GREEN"]),
             ("ПРИОРИТЕТ", fmt_int(total_prio), p["AMBER"])]
    cw = (W - 2 * M - 3 * gap) / 4
    for i, (label, value, color) in enumerate(chips):
        x = M + i * (cw + gap)
        theme.panel(d, (x, y0, x + cw, y0 + chips_h - 18),
                    fill=p["PANEL"], outline=p["BORDER"])
        d.rectangle((x + 18, y0 + 22, x + 24, y0 + chips_h - 40), fill=color)
        d.text((x + 40, y0 + 18), label, font=font("bold", 22), fill=p["MUTED"])
        d.text((x + 40, y0 + 48), value, font=font("bold", 46), fill=p["TEXT"])

    # ---- легенда ----
    y1 = y0 + chips_h
    lx = M
    for label, color in (("легковые", p["GREEN"]), ("грузовые", p["BLUE"]),
                         ("автобусы / мото", p["PURPLE"])):
        d.ellipse((lx, y1 + 22, lx + 22, y1 + 44), fill=color)
        d.text((lx + 32, y1 + 20), label, font=font("reg", 26), fill=p["MUTED"])
        lx += 48 + d.textlength(label, font=font("reg", 26)) + 46
    d.text((W - M, y1 + 52), "цвет числа — уровень загрузки",
           font=font("ital", 24), fill=p["MUTED"], anchor="ra")

    # ---- строки зон ----
    max_all = max([z.get("countAll", 0) for z in rows] + [1])
    bar_x, bar_w = M, W - 2 * M
    y2 = y1 + legend_h + gap
    num_col = 190
    for i, z in enumerate(rows):
        ry = y2 + i * (row_h + gap)
        car = z.get("countCar", 0)
        truck = z.get("countTruck", 0)
        bus = z.get("countBus", 0)
        moto = z.get("countMotorcycle", 0)
        prio = z.get("countPriority", 0)
        allc = z.get("countAll", 0)
        load = _load_color(p, truck, car)

        theme.panel(d, (bar_x, ry, bar_x + bar_w, ry + row_h),
                    fill=p["PANEL"], outline=p["BORDER"])
        d.text((bar_x + 24, ry + 14), z.get("name", "?"),
               font=font("bold", 34), fill=p["TEXT"])
        detail = f"груз {fmt_int(truck)} · легк {fmt_int(car)}"
        if bus or moto:
            detail += f" · автоб/мото {fmt_int(bus + moto)}"
        if prio:
            detail += f" · приор {fmt_int(prio)}"
        detail_w = d.textlength(detail, font=font("reg", 24))
        d.text((W - M - num_col - detail_w, ry + 20), detail,
               font=font("reg", 24), fill=p["MUTED"])

        by0, by1 = ry + 62, ry + 86
        bar_right = bar_x + bar_w - 24 - num_col
        d.rounded_rectangle((bar_x + 24, by0, bar_right, by1), radius=12,
                            fill=p["TRACK"])
        full = bar_right - bar_x - 24
        x = bar_x + 24
        for v, c in ((car, p["GREEN"]), (truck, p["BLUE"]),
                     (bus + moto, p["PURPLE"])):
            if v > 0:
                wpx = max(1, int(full * v / max_all))
                d.rectangle((x, by0, x + wpx, by1), fill=c)
                x += wpx
        d.text((bar_x + bar_w - 24, (by0 + by1) // 2 - 8), fmt_int(allc),
               font=font("bold", 44), fill=load, anchor="rm")

    # ---- подвал ----
    fy = y2 + len(rows) * (row_h + gap) + 10
    theme.footer(d, W, M, fy, source_label, watermark_text, p)

    theme.watermark(img, watermark_text, p)
    return theme.save_png(img)


def build_text_summary(zones: list, as_of) -> str:
    """Текстовая подпись к инфографике очередей (HTML)."""
    fmt_int = theme.fmt_int
    rows = sorted(zones, key=lambda z: z.get("countTruck", 0), reverse=True)
    total_all = sum(z.get("countAll", 0) for z in zones)
    total_car = sum(z.get("countCar", 0) for z in zones)
    total_truck = sum(z.get("countTruck", 0) for z in zones)
    lines = [
        f"🚧 <b>Очереди в зонах ожидания</b> — {as_of.strftime('%d.%m.%Y %H:%M')} (Минск)",
        f"Всего: <b>{fmt_int(total_all)}</b> 🚗 {fmt_int(total_car)} · 🚛 {fmt_int(total_truck)}",
        "",
    ]
    for z in rows:
        truck, car, allc = (z.get("countTruck", 0), z.get("countCar", 0),
                            z.get("countAll", 0))
        v = truck if truck else car
        dot = "🟢" if v <= 30 else "🟡" if v <= 120 else "🟠" if v <= 400 else "🔴"
        prio = z.get("countPriority", 0)
        extra = f" · приор {fmt_int(prio)}" if prio else ""
        lines.append(f"{dot} <b>{_html.escape(z.get('name', '?'))}</b> — "
                     f"{fmt_int(allc)} (🚛 {fmt_int(truck)} / 🚗 {fmt_int(car)}{extra})")
    return "\n".join(lines)
