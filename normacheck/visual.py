"""Наглядный результат проверки: индекс соответствия и схема здания с подсветкой зон.

Каждое правило проверки относится к зоне здания (вход, лестница, лифт, квартиры…).
Зона красится в цвет худшего статуса своих замечаний: красный — нарушение,
жёлтый — нужно уточнить, зелёный — соответствует, серый — не проверялось.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import i18n
from .rules import OK, VIOLATION, WARNING, Finding

# зона → (название, префиксы rule_id)
ZONES: dict[str, tuple[str, tuple[str, ...]]] = {
    "roof": ("Кровля", ("ROOF-", "HEIGHT-75")),
    "lift": ("Лифт", ("LIFT-",)),
    "stair": ("Лестница", ("STAIR-",)),
    "corridor": ("Коридоры", ("CORRIDOR-",)),
    "apartments": ("Квартиры", ("ROOM-", "HEIGHT-ROOM", "HEIGHT-HALL")),
    "balcony": ("Балконы, аварийные выходы", ("EMERGENCY-", "BALCONY-")),
    "entrance": ("Вход и эвакуационные выходы", ("EXIT-", "DOOR-", "THRESHOLD")),
    "ramp": ("Пандус", ("RAMP-",)),
    "parking": ("Парковка МГН", ("PARKING-",)),
    "sun": ("Инсоляция квартир", ("INSOLATION-BREAK", "INSOLATION")),
    "playground": ("Детская площадка", ("INSOLATION-PLAYGROUND",)),
}

COLORS = {  # заливка, обводка, текст
    VIOLATION: ("#fde3e3", "#d64545", "#a32020"),
    WARNING: ("#fff4d6", "#e0a526", "#8a6100"),
    OK: ("#e3f5ea", "#2e9e6a", "#1d6b46"),
    None: ("#f1f2f5", "#b5bac4", "#7a8090"),
}
ICON = {VIOLATION: "🔴", WARNING: "🟡", OK: "🟢", None: "⚪"}


@dataclass
class Zone:
    key: str
    name: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def status(self) -> str | None:
        st = {f.status for f in self.findings}
        for s in (VIOLATION, WARNING, OK):
            if s in st:
                return s
        return None

    @property
    def n_bad(self) -> int:
        return sum(1 for f in self.findings if f.status == VIOLATION)


def zone_of(rule_id: str) -> str:
    # INSOLATION-PLAYGROUND проверяем раньше общего INSOLATION
    if rule_id.startswith("INSOLATION-PLAYGROUND"):
        return "playground"
    for key, (_, prefixes) in ZONES.items():
        if key != "playground" and any(rule_id.startswith(p) for p in prefixes):
            return key
    return "apartments"


def group_by_zone(findings: list[Finding], lang: str = "ru") -> dict[str, Zone]:
    zones = {k: Zone(k, i18n.zone_name(k, lang)) for k in ZONES}
    for f in findings:
        zones[zone_of(f.rule_id)].findings.append(f)
    return zones


def score_level(score: float, lang: str = "ru") -> tuple[str, str]:
    """Цвет и подпись для индекса соответствия."""
    if score >= 85:
        return "#2e9e6a", i18n.t("Высокое соответствие нормам", lang)
    if score >= 60:
        return "#e0a526", i18n.t("Есть что исправить", lang)
    return "#d64545", i18n.t("Много нарушений", lang)


def gauge_svg(score: float, lang: str = "ru") -> str:
    """Полукруглая шкала 0–100 % с цветом по уровню."""
    import math
    color, label = score_level(score, lang)
    r, cx, cy = 90, 120, 115
    s = max(0.0, min(100.0, score)) / 100
    ang = math.pi * (1 - s)
    x, y = cx + r * math.cos(ang), cy - r * math.sin(ang)
    large = 0  # дуга не больше 180°
    arc = (f'<path d="M {cx - r} {cy} A {r} {r} 0 {large} 1 {x:.1f} {y:.1f}" fill="none" '
           f'stroke="{color}" stroke-width="20" stroke-linecap="round"/>') if s > 0.005 else ""
    return (
        f'<svg viewBox="0 0 240 150" width="100%" style="max-width:300px;display:block;margin:auto" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Индекс соответствия {score:.0f}%">'
        f'<path d="M {cx - r} {cy} A {r} {r} 0 0 1 {cx + r} {cy}" fill="none" stroke="#e6e8ee" '
        f'stroke-width="20" stroke-linecap="round"/>{arc}'
        f'<text x="{cx}" y="{cy - 12}" text-anchor="middle" font-size="40" font-weight="700" '
        f'fill="{color}" font-family="sans-serif">{score:.0f}%</text>'
        f'<text x="{cx}" y="{cy + 26}" text-anchor="middle" font-size="13" fill="#555c6b" '
        f'font-family="sans-serif">{label}</text></svg>'
    )


def building_svg(zones: dict[str, Zone], lang: str = "ru") -> str:
    """Схематичный разрез жилого дома: каждая зона окрашена по своему статусу."""
    def c(key):
        return COLORS[zones[key].status]

    def badge(key, x, y):
        z = zones[key]
        if z.status is None:
            return ""
        fill, stroke, text = COLORS[z.status]
        n = z.n_bad or len(z.findings)
        mark = "!" if z.status == VIOLATION else ("?" if z.status == WARNING else "✓")
        return (f'<g><circle cx="{x}" cy="{y}" r="12" fill="{stroke}"/>'
                f'<text x="{x}" y="{y + 4.5}" text-anchor="middle" font-size="13" font-weight="700" '
                f'fill="#fff" font-family="sans-serif">{mark if z.status != VIOLATION else n}</text></g>')

    def label(x, y, text, anchor="middle"):
        return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="12.5" fill="#3a4150" '
                f'font-family="sans-serif">{text}</text>')

    parts = []
    W, H, G = 820, 430, 380  # ширина, высота, уровень земли
    bx, bw, top, fh, nf = 300, 300, 120, 50, 5  # здание: x, ширина, верх, высота этажа, этажей
    # солнце (инсоляция)
    f_, s_, _ = c("sun")
    parts.append(f'<g><circle cx="760" cy="62" r="26" fill="{f_}" stroke="{s_}" stroke-width="3"/>'
                 + "".join(f'<line x1="{760 + 34 * dx}" y1="{62 + 34 * dy}" x2="{760 + 44 * dx}" '
                           f'y2="{62 + 44 * dy}" stroke="{s_}" stroke-width="3" stroke-linecap="round"/>'
                           for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7)])
                 + "</g>")
    parts.append(badge("sun", 786, 36))
    parts.append(label(760, 122, i18n.svg_label("sun", lang)))
    parts.append(f'<line x1="736" y1="84" x2="{bx + bw}" y2="{top + 30}" stroke="{s_}" stroke-width="2" '
                 f'stroke-dasharray="6 5"/>')
    # земля
    parts.append(f'<line x1="10" y1="{G}" x2="{W - 10}" y2="{G}" stroke="#8a90a0" stroke-width="2"/>')
    # кровля: парапет и ограждение
    f_, s_, _ = c("roof")
    parts.append(f'<rect x="{bx - 6}" y="{top - 22}" width="{bw + 12}" height="22" rx="3" fill="{f_}" '
                 f'stroke="{s_}" stroke-width="2.5"/>')
    parts.append("".join(f'<line x1="{x}" y1="{top - 40}" x2="{x}" y2="{top - 22}" stroke="{s_}" stroke-width="2"/>'
                         for x in range(bx, bx + bw + 1, 30))
                 + f'<line x1="{bx}" y1="{top - 40}" x2="{bx + bw}" y2="{top - 40}" stroke="{s_}" stroke-width="2"/>')
    parts.append(badge("roof", bx + bw + 22, top - 30))
    parts.append(label(bx - 14, top - 26, i18n.svg_label("roof", lang), "end"))
    # корпус
    parts.append(f'<rect x="{bx}" y="{top}" width="{bw}" height="{G - top}" fill="#ffffff" stroke="#5b6170" '
                 f'stroke-width="2.5"/>')
    # квартиры (правая часть) — окна
    ax, aw = bx + 130, bw - 130
    f_, s_, _ = c("apartments")
    parts.append(f'<rect x="{ax}" y="{top}" width="{aw}" height="{G - top - fh}" fill="{f_}" stroke="{s_}" '
                 f'stroke-width="2"/>')
    for i in range(nf - 1):
        y = top + i * fh
        parts.append(f'<line x1="{ax}" y1="{y + fh}" x2="{ax + aw}" y2="{y + fh}" stroke="{s_}" stroke-width="1"/>')
        for k in range(3):
            parts.append(f'<rect x="{ax + 14 + k * 52}" y="{y + 14}" width="30" height="22" rx="2" fill="#ffffff" '
                         f'stroke="{s_}" stroke-width="1.5"/>')
    parts.append(badge("apartments", ax + aw - 14, top + 14))
    # коридор — полоса на каждом этаже между ядром и квартирами
    cx_ = bx + 100
    f_, s_, _ = c("corridor")
    parts.append(f'<rect x="{cx_}" y="{top}" width="30" height="{G - top}" fill="{f_}" stroke="{s_}" '
                 f'stroke-width="2"/>')
    parts.append(badge("corridor", cx_ + 15, top + fh * 3 + 20))
    # лестница — зигзаг маршей
    sx, sw = bx, 60
    f_, s_, _ = c("stair")
    parts.append(f'<rect x="{sx}" y="{top}" width="{sw}" height="{G - top}" fill="{f_}" stroke="{s_}" stroke-width="2"/>')
    for i in range(nf):
        y = top + i * fh
        if i % 2 == 0:
            parts.append(f'<line x1="{sx + 6}" y1="{y + fh - 6}" x2="{sx + sw - 6}" y2="{y + 6}" stroke="{s_}" stroke-width="3"/>')
        else:
            parts.append(f'<line x1="{sx + sw - 6}" y1="{y + fh - 6}" x2="{sx + 6}" y2="{y + 6}" stroke="{s_}" stroke-width="3"/>')
    parts.append(badge("stair", sx + sw / 2, top + 14))
    # лифт — шахта с кабиной
    lx, lw = bx + 60, 40
    f_, s_, _ = c("lift")
    parts.append(f'<rect x="{lx}" y="{top}" width="{lw}" height="{G - top}" fill="{f_}" stroke="{s_}" stroke-width="2"/>')
    parts.append(f'<rect x="{lx + 8}" y="{top + fh * 2 + 8}" width="{lw - 16}" height="{fh - 16}" fill="#fff" '
                 f'stroke="{s_}" stroke-width="2"/><line x1="{lx + lw / 2}" y1="{top}" x2="{lx + lw / 2}" '
                 f'y2="{top + fh * 2 + 8}" stroke="{s_}" stroke-width="1.5"/>')
    parts.append(badge("lift", lx + lw / 2, top + fh + 10))
    # балконы — плиты на правом фасаде
    f_, s_, _ = c("balcony")
    for i in range(nf - 1):
        y = top + i * fh + fh - 8
        parts.append(f'<rect x="{bx + bw}" y="{y}" width="34" height="8" fill="{f_}" stroke="{s_}" stroke-width="2"/>'
                     f'<line x1="{bx + bw + 34}" y1="{y}" x2="{bx + bw + 34}" y2="{y - 20}" stroke="{s_}" stroke-width="2"/>')
    parts.append(badge("balcony", bx + bw + 52, top + fh * 2 + 10))
    parts.append(label(bx + bw + 70, top + fh * 3 + 6, i18n.svg_label("balcony", lang), "start"))
    # вход: первый этаж ядра, дверь
    f_, s_, _ = c("entrance")
    ey = G - fh
    parts.append(f'<rect x="{bx}" y="{ey}" width="{bw}" height="{fh}" fill="{f_}" stroke="{s_}" stroke-width="2"/>')
    parts.append(f'<rect x="{bx + 12}" y="{G - 38}" width="24" height="38" fill="#fff" stroke="{s_}" stroke-width="2.5"/>')
    parts.append(badge("entrance", bx + bw - 22, ey + fh / 2))
    parts.append(label(bx + bw / 2 + 2, ey + fh / 2 + 5, i18n.svg_label("entrance", lang)))
    # пандус — наклонная плоскость к двери
    f_, s_, _ = c("ramp")
    parts.append(f'<polygon points="{bx - 150},{G} {bx},{G} {bx},{G - 18}" fill="{f_}" stroke="{s_}" stroke-width="2.5"/>'
                 f'<line x1="{bx - 150}" y1="{G - 14}" x2="{bx}" y2="{G - 32}" stroke="{s_}" stroke-width="2"/>')
    parts.append(badge("ramp", bx - 70, G - 40))
    parts.append(label(bx - 75, G + 20, i18n.svg_label("ramp", lang)))
    # парковка — машина и знак
    f_, s_, _ = c("parking")
    px = 40
    parts.append(f'<rect x="{px}" y="{G - 30}" width="70" height="20" rx="6" fill="{f_}" stroke="{s_}" stroke-width="2.5"/>'
                 f'<rect x="{px + 14}" y="{G - 44}" width="40" height="16" rx="5" fill="{f_}" stroke="{s_}" stroke-width="2.5"/>'
                 f'<circle cx="{px + 16}" cy="{G - 8}" r="7" fill="#fff" stroke="{s_}" stroke-width="2.5"/>'
                 f'<circle cx="{px + 54}" cy="{G - 8}" r="7" fill="#fff" stroke="{s_}" stroke-width="2.5"/>'
                 f'<rect x="{px + 84}" y="{G - 70}" width="22" height="22" rx="3" fill="{s_}"/>'
                 f'<line x1="{px + 95}" y1="{G - 48}" x2="{px + 95}" y2="{G}" stroke="{s_}" stroke-width="2.5"/>'
                 f'<text x="{px + 95}" y="{G - 54}" text-anchor="middle" font-size="14" fill="#fff" '
                 f'font-family="sans-serif" font-weight="700">P</text>')
    parts.append(badge("parking", px + 70, G - 56))
    parts.append(label(px + 50, G + 20, i18n.svg_label("parking", lang)))
    # детская площадка — качели
    f_, s_, _ = c("playground")
    gx = 690
    parts.append(f'<g><line x1="{gx}" y1="{G}" x2="{gx + 20}" y2="{G - 50}" stroke="{s_}" stroke-width="3"/>'
                 f'<line x1="{gx + 40}" y1="{G}" x2="{gx + 20}" y2="{G - 50}" stroke="{s_}" stroke-width="3"/>'
                 f'<line x1="{gx + 60}" y1="{G}" x2="{gx + 80}" y2="{G - 50}" stroke="{s_}" stroke-width="3"/>'
                 f'<line x1="{gx + 100}" y1="{G}" x2="{gx + 80}" y2="{G - 50}" stroke="{s_}" stroke-width="3"/>'
                 f'<line x1="{gx + 20}" y1="{G - 50}" x2="{gx + 80}" y2="{G - 50}" stroke="{s_}" stroke-width="3"/>'
                 f'<line x1="{gx + 44}" y1="{G - 50}" x2="{gx + 44}" y2="{G - 18}" stroke="{s_}" stroke-width="1.5"/>'
                 f'<line x1="{gx + 56}" y1="{G - 50}" x2="{gx + 56}" y2="{G - 18}" stroke="{s_}" stroke-width="1.5"/>'
                 f'<rect x="{gx + 40}" y="{G - 20}" width="20" height="5" fill="{f_}" stroke="{s_}" stroke-width="2"/></g>')
    parts.append(badge("playground", gx + 100, G - 58))
    parts.append(label(gx + 50, G + 20, i18n.svg_label("playground", lang)))
    # подписи ядра: слева от здания, с выносками
    for text, y, tx in [(i18n.svg_label("stair", lang), top + 34, sx + 14), (i18n.svg_label("lift", lang), top + fh + 34, lx + lw / 2),
                        (i18n.svg_label("corridor", lang), top + fh * 2 + 34, cx_ + 15)]:
        parts.append(label(bx - 16, y + 4, text, "end"))
        parts.append(f'<line x1="{bx - 12}" y1="{y}" x2="{tx}" y2="{y}" stroke="#5b6170" stroke-width="1.2" '
                     f'stroke-dasharray="3 3"/><circle cx="{tx}" cy="{y}" r="3" fill="#5b6170"/>')
    parts.append(label(ax + aw / 2, top - 50, i18n.svg_label("apartments", lang)))

    legend = "".join(
        f'<rect x="{20 + i * 150}" y="16" width="16" height="16" rx="3" fill="{COLORS[s][0]}" stroke="{COLORS[s][1]}" stroke-width="2"/>'
        f'<text x="{42 + i * 150}" y="29" font-size="13" fill="#3a4150" font-family="sans-serif">{t}</text>'
        for i, (s, t) in enumerate([(VIOLATION, i18n.t("Нарушение", lang)), (WARNING, i18n.t("Уточнить", lang)),
                                    (OK, i18n.t("Соответствует", lang)), (None, i18n.t("Не проверялось", lang))]))
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" '
            f'aria-label="building diagram" style="background:#fafbfd;border-radius:12px">'
            + legend + "".join(parts) + "</svg>")
