"""Детерминированная проверка параметров проекта по базе норм.

Числа сравнивает код, а не языковая модель: модель может ошибиться в арифметике,
правило — нет. ИИ подключается до (извлечение параметров из текста) и после
(объяснение замечаний и рекомендации).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

OK, VIOLATION, WARNING = "ok", "violation", "warning"
STATUS_RU = {OK: "Соответствует", VIOLATION: "Нарушение", WARNING: "Проверить"}

ROOM_TYPES = ["общая комната", "спальня", "кухня", "кухня-столовая (кухонная зона)", "кухня-ниша"]
COLD_SUBREGIONS = {"IА", "IБ", "IГ", "IД", "IVА"}  # кириллица
SUBREGIONS = ["не задан", "IА", "IБ", "IВ", "IГ", "IД", "IIА", "IIБ", "IIВ", "IIГ", "IIIА", "IIIБ", "IIIВ", "IVА", "IVБ", "IVВ", "IVГ"]


@dataclass
class Room:
    apartment: str = "кв. 1"
    apartment_rooms: int = 1
    name: str = ""
    type: str = "общая комната"
    area_m2: float = 0.0
    persons: int = 1


@dataclass
class ProjectParams:
    name: str = "Проект"
    building_type: str = "жилой многоквартирный"
    floors: int | None = None
    building_height_m: float | None = None
    top_floor_level_m: float | None = None
    climate_subregion: str | None = None
    latitude: float | None = None
    # помещения
    ceiling_height_m: float | None = None
    hall_height_m: float | None = None
    # коридоры и лестницы
    corridor_width_m: float | None = None
    corridor_length_m: float | None = None
    stair_type: str | None = None  # "секционный" | "коридорный"
    stair_width_m: float | None = None
    stair_slope_x: float | None = None  # уклон 1:x
    stair_gap_mm: float | None = None
    staircases_count: int | None = None
    # выходы
    exit_width_m: float | None = None
    exit_height_m: float | None = None
    evacuees_per_exit: int | None = None
    apartments_area_per_floor_m2: float | None = None
    has_emergency_exits: bool | None = None
    balcony_blind_wall_m: float | None = None
    # лифты
    has_lift: bool | None = None
    lift_cabin_max_side_mm: float | None = None
    # кровля
    roof_slope_percent: float | None = None
    roof_fence: bool | None = None
    # МГН
    ramp_slope_percent: float | None = None
    ramp_rise_m: float | None = None
    ramp_width_m: float | None = None
    ramp_flight_length_m: float | None = None
    entrance_door_width_m: float | None = None
    threshold_height_m: float | None = None
    mgn_corridor_width_m: float | None = None
    parking_total: int | None = None
    parking_mgn: int | None = None
    parking_mgn_distance_m: float | None = None
    # инсоляция
    insolation_hours: float | None = None
    insolation_interrupted: bool | None = None
    playground_insolation_hours: float | None = None
    rooms: list[Room] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ProjectParams":
        known = {f.name: f for f in fields(cls)}
        kwargs = {}
        for k, v in (d or {}).items():
            if k not in known or v is None or v == "":
                continue
            if k == "rooms":
                rooms = []
                for r in v or []:
                    try:
                        rooms.append(Room(**{kk: vv for kk, vv in r.items()
                                             if kk in Room.__dataclass_fields__ and vv is not None}))
                    except (TypeError, ValueError):
                        continue
                kwargs[k] = rooms
                continue
            typ = str(known[k].type)
            try:
                if "bool" in typ:
                    kwargs[k] = v if isinstance(v, bool) else str(v).strip().lower() in {"true", "да", "1", "есть"}
                elif "int" in typ:
                    kwargs[k] = int(float(str(v).replace(",", ".")))
                elif "float" in typ:
                    kwargs[k] = float(str(v).replace(",", "."))
                else:
                    kwargs[k] = str(v)
            except (TypeError, ValueError):
                continue
        return cls(**kwargs)

    def filled_count(self) -> int:
        n = sum(1 for f in fields(self) if f.name not in {"name", "building_type", "rooms"}
                and getattr(self, f.name) is not None)
        return n + len(self.rooms)


@dataclass
class Finding:
    rule_id: str
    title: str
    status: str
    actual: str
    required: str
    norm_ids: list[str]
    message: str
    advice: str = ""

    @property
    def status_ru(self) -> str:
        return STATUS_RU[self.status]


def _fmt(x: float, unit: str = "м") -> str:
    s = f"{x:.3f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{s} {unit}".strip()


def _min(findings, rule_id, title, actual, required, norm_ids, unit="м", advice="", what=""):
    """Правило вида «не менее»."""
    ok = actual + 1e-9 >= required
    findings.append(Finding(
        rule_id, title, OK if ok else VIOLATION, _fmt(actual, unit), f"не менее {_fmt(required, unit)}", norm_ids,
        (f"{what or title}: {_fmt(actual, unit)} — соответствует (норма не менее {_fmt(required, unit)})." if ok else
         f"{what or title}: {_fmt(actual, unit)}, требуется не менее {_fmt(required, unit)}. "
         f"Не хватает {_fmt(required - actual, unit)}."),
        "" if ok else advice))


def _max(findings, rule_id, title, actual, limit, norm_ids, unit="м", advice="", what=""):
    """Правило вида «не более»."""
    ok = actual <= limit + 1e-9
    findings.append(Finding(
        rule_id, title, OK if ok else VIOLATION, _fmt(actual, unit), f"не более {_fmt(limit, unit)}", norm_ids,
        (f"{what or title}: {_fmt(actual, unit)} — соответствует (норма не более {_fmt(limit, unit)})." if ok else
         f"{what or title}: {_fmt(actual, unit)}, допускается не более {_fmt(limit, unit)}. "
         f"Превышение на {_fmt(actual - limit, unit)}."),
        "" if ok else advice))


def check_project(p: ProjectParams) -> list[Finding]:
    f: list[Finding] = []
    residential = "жил" in (p.building_type or "").lower()

    # --- Помещения квартир -------------------------------------------------
    for r in p.rooms:
        if not r.area_m2:
            continue
        label = f"{r.apartment}, {r.name or r.type}"
        t = r.type.lower()
        if "общ" in t or "гостин" in t:
            req = 14.0 if r.apartment_rooms <= 1 else 16.0
            _min(f, "ROOM-LIVING", f"Площадь общей комнаты ({label})", r.area_m2, req, ["RES-AREAS"], "м²",
                 "Увеличить комнату за счёт смежного помещения или изменить состав квартиры.")
        elif "спальн" in t:
            req = 10.0 if r.persons >= 2 else 8.0
            _min(f, "ROOM-BEDROOM", f"Площадь спальни ({label})", r.area_m2, req, ["RES-AREAS"], "м²",
                 "Сдвинуть перегородку либо рассчитать спальню на одного человека.")
        elif "ниш" in t:
            _min(f, "ROOM-KITCHEN-NICHE", f"Площадь кухни-ниши ({label})", r.area_m2, 5.0, ["RES-AREAS"], "м²",
                 "Увеличить кухню-нишу до 5 м².")
        elif "столов" in t or "зон" in t:
            _min(f, "ROOM-KITCHEN-ZONE", f"Кухонная зона кухни-столовой ({label})", r.area_m2, 6.0,
                 ["RES-AREAS"], "м²", "Увеличить кухонную зону до 6 м².")
        elif "кух" in t:
            _min(f, "ROOM-KITCHEN", f"Площадь кухни ({label})", r.area_m2, 8.0, ["RES-AREAS"], "м²",
                 "Увеличить кухню до 8 м² или перейти на кухню-столовую/кухню-нишу (для однокомнатной квартиры).")

    if p.ceiling_height_m is not None and residential:
        sub = (p.climate_subregion or "").upper().replace("A", "А").replace("B", "В")
        if sub in COLD_SUBREGIONS:
            _min(f, "HEIGHT-ROOM", f"Высота жилых комнат и кухни (подрайон {sub})", p.ceiling_height_m, 2.7,
                 ["RES-HEIGHT"], advice="Увеличить высоту этажа: для этого климатического подрайона нужно 2,7 м в чистоте.")
        else:
            _min(f, "HEIGHT-ROOM", "Высота жилых комнат и кухни", p.ceiling_height_m, 2.5, ["RES-HEIGHT"],
                 advice="Увеличить высоту этажа до получения 2,5 м от пола до потолка.")
            if not p.climate_subregion or p.climate_subregion == "не задан":
                f.append(Finding("HEIGHT-ROOM-CLIMATE", "Климатический подрайон не указан", WARNING, "—",
                                 "указать подрайон", ["RES-HEIGHT"],
                                 "Для подрайонов IА, IБ, IГ, IД и IVА минимальная высота — 2,7 м. "
                                 "Уточните подрайон по СП РК 2.04-01-2017 «Строительная климатология»."))
    if p.hall_height_m is not None and residential:
        _min(f, "HEIGHT-HALL", "Высота внутриквартирных коридоров и передних", p.hall_height_m, 2.1,
             ["RES-HEIGHT"], advice="Убрать пониженные участки потолка/антресоли на путях движения.")

    # --- Коридоры, лестницы, выходы ---------------------------------------
    if p.corridor_width_m is not None and residential:
        if p.corridor_length_m is None:
            _min(f, "CORRIDOR-WIDTH", "Ширина внеквартирного коридора", p.corridor_width_m, 1.4,
                 ["FIRE-RES-CORRIDOR"], advice="Расширить коридор до 1,4 м (до 1,6 м при длине более 40 м).")
            f.append(Finding("CORRIDOR-LENGTH", "Длина коридора не указана", WARNING, "—", "указать длину",
                             ["FIRE-RES-CORRIDOR"],
                             "При длине коридора более 40 м его ширина должна быть не менее 1,6 м — укажите длину."))
        else:
            req = 1.4 if p.corridor_length_m <= 40 else 1.6
            _min(f, "CORRIDOR-WIDTH", f"Ширина внеквартирного коридора (длина {_fmt(p.corridor_length_m)})",
                 p.corridor_width_m, req, ["FIRE-RES-CORRIDOR"],
                 advice=f"Расширить коридор до {_fmt(req)} либо сократить его длину/добавить лестничную клетку.")
    elif p.corridor_width_m is not None:
        _min(f, "CORRIDOR-WIDTH", "Ширина пути эвакуации по коридору", p.corridor_width_m,
             1.2 if (p.evacuees_per_exit or 0) > 50 else 1.0, ["FIRE-PATH-WIDTH"],
             advice="Расширить коридор до нормативной ширины пути эвакуации.")

    if p.stair_width_m is not None:
        corridor_type = "корид" in (p.stair_type or "").lower()
        _min(f, "STAIR-WIDTH", "Ширина лестничного марша" + (" (коридорный тип)" if corridor_type else ""),
             p.stair_width_m, 1.2 if corridor_type else 1.05, ["FIRE-STAIR-TABLE"],
             advice="Увеличить ширину марша (расстояние между стеной и ограждением).")
    if p.stair_slope_x is not None:
        req_x = 1.5 if (p.floors or 3) <= 2 else 1.75
        ok = p.stair_slope_x + 1e-9 >= req_x
        f.append(Finding("STAIR-SLOPE", "Уклон лестничного марша", OK if ok else VIOLATION,
                         f"1:{_fmt(p.stair_slope_x, '')}", f"не круче 1:{_fmt(req_x, '')}", ["FIRE-STAIR-TABLE"],
                         f"Уклон марша 1:{_fmt(p.stair_slope_x, '')} — " +
                         ("соответствует." if ok else f"круче допустимого 1:{_fmt(req_x, '')}."),
                         "" if ok else "Уменьшить высоту подступенка или увеличить проступь (например, 150 × 300 мм = 1:2)."))
    if p.stair_gap_mm is not None:
        _min(f, "STAIR-GAP", "Зазор между маршами лестницы", p.stair_gap_mm, 75, ["FIRE-204"], "мм",
             "Раздвинуть марши: зазор нужен для прокладки пожарного рукава.")

    if p.exit_width_m is not None:
        many = (p.evacuees_per_exit or 0) > 50
        _min(f, "EXIT-WIDTH", "Ширина эвакуационного выхода" + (" (более 50 человек)" if many else ""),
             p.exit_width_m, 1.2 if many else 0.8, ["FIRE-EXIT-SIZE"],
             advice="Заменить дверной блок на более широкий (ширина считается в свету).")
    if p.exit_height_m is not None:
        _min(f, "EXIT-HEIGHT", "Высота эвакуационного выхода", p.exit_height_m, 1.9, ["FIRE-EXIT-SIZE"],
             advice="Увеличить высоту проёма до 1,9 м в свету.")

    if residential and p.top_floor_level_m is not None and p.apartments_area_per_floor_m2 is not None:
        one_stair = (p.staircases_count or 1) <= 1
        if p.top_floor_level_m > 15 and p.apartments_area_per_floor_m2 < 500 and one_stair:
            if p.has_emergency_exits is None:
                f.append(Finding("EMERGENCY-EXIT", "Аварийные выходы из квартир выше 15 м", WARNING, "не указано",
                                 "аварийный выход обязателен", ["FIRE-190", "FIRE-186.1"],
                                 "Квартиры выше 15 м при одной лестничной клетке и площади квартир на этаже менее 500 м² "
                                 "должны иметь аварийный выход. В описании проекта он не указан."))
            else:
                f.append(Finding("EMERGENCY-EXIT", "Аварийные выходы из квартир выше 15 м",
                                 OK if p.has_emergency_exits else VIOLATION,
                                 "есть" if p.has_emergency_exits else "нет", "аварийный выход обязателен",
                                 ["FIRE-190", "FIRE-186.1"],
                                 "Аварийные выходы предусмотрены." if p.has_emergency_exits else
                                 "Квартиры выше 15 м при одной лестничной клетке и площади квартир на этаже менее 500 м² "
                                 "не имеют аварийного выхода.",
                                 "" if p.has_emergency_exits else
                                 "Предусмотреть выход на балкон/лоджию с глухим простенком не менее 1,2 м "
                                 "либо вторую лестничную клетку."))
    if p.balcony_blind_wall_m is not None:
        _min(f, "BALCONY-WALL", "Глухой простенок на балконе (аварийный выход)", p.balcony_blind_wall_m, 1.2,
             ["FIRE-186.1"], advice="Сместить оконный проём или удлинить балкон, чтобы простенок был 1,2 м.")

    # --- Лифты ------------------------------------------------------------
    if residential and p.top_floor_level_m is not None and p.top_floor_level_m > 12:
        if p.has_lift is False:
            f.append(Finding("LIFT-REQUIRED", "Наличие лифта", VIOLATION, "лифта нет",
                             "лифт обязателен при отметке более 12 м", ["RES-LIFT"],
                             f"Отметка пола верхнего жилого этажа {_fmt(p.top_floor_level_m)} — больше 12 м, лифт обязателен.",
                             "Предусмотреть лифт; кабина одного из лифтов — 2100 мм по глубине или ширине."))
        elif p.has_lift:
            f.append(Finding("LIFT-REQUIRED", "Наличие лифта", OK, "лифт есть",
                             "лифт обязателен при отметке более 12 м", ["RES-LIFT"], "Лифт предусмотрен."))
    if p.lift_cabin_max_side_mm is not None:
        _min(f, "LIFT-CABIN", "Больший размер кабины лифта (носилки, кресло-коляска)", p.lift_cabin_max_side_mm,
             2100, ["RES-LIFT", "MGN-4.3.4.1"], "мм", "Заменить один из лифтов на модель с кабиной 2100 мм.")

    # --- Кровля -----------------------------------------------------------
    if p.building_height_m is not None and p.roof_fence is not None:
        slope = p.roof_slope_percent if p.roof_slope_percent is not None else 0.0
        limit = 10.0 if slope <= 12 else 7.0
        if p.building_height_m > limit:
            f.append(Finding("ROOF-FENCE", "Ограждение кровли", OK if p.roof_fence else VIOLATION,
                             "есть" if p.roof_fence else "нет", f"обязательно при высоте более {_fmt(limit)}",
                             ["FIRE-206"],
                             "Ограждение кровли предусмотрено." if p.roof_fence else
                             f"Здание высотой {_fmt(p.building_height_m)} (уклон кровли {_fmt(slope, '%')}) "
                             "должно иметь ограждение кровли.",
                             "" if p.roof_fence else "Предусмотреть ограждение/парапет по периметру кровли."))
    if p.building_height_m is not None and residential and p.building_height_m > 75:
        f.append(Finding("HEIGHT-75", "Высота здания более 75 м", WARNING, _fmt(p.building_height_m),
                         "до 75 м включительно", ["RES-HEIGHT-LIMIT"],
                         "Нормы для жилых многоквартирных зданий действуют до 75 м. Для более высоких зданий "
                         "нужны специальные технические условия.", "Разработать и согласовать СТУ."))

    # --- МГН --------------------------------------------------------------
    if p.ramp_slope_percent is not None:
        if p.ramp_slope_percent <= 5 + 1e-9:
            _max(f, "RAMP-SLOPE", "Уклон пандуса", p.ramp_slope_percent, 5, ["MGN-4.3.2.30"], "%")
        elif p.ramp_slope_percent <= 8 + 1e-9 and p.ramp_rise_m is not None and p.ramp_rise_m <= 0.8:
            f.append(Finding("RAMP-SLOPE", "Уклон пандуса", WARNING, _fmt(p.ramp_slope_percent, "%"),
                             "не более 5 % (до 8 % в затесненных местах)", ["MGN-4.3.2.30"],
                             f"Уклон {_fmt(p.ramp_slope_percent, '%')} допускается только в затесненных местах "
                             "при высоте подъёма не более 0,8 м — это нужно обосновать в проекте.",
                             "По возможности удлинить пандус до уклона 5 % (1:20)."))
        else:
            _max(f, "RAMP-SLOPE", "Уклон пандуса", p.ramp_slope_percent, 5, ["MGN-4.3.2.30"], "%",
                 "Удлинить пандус: при уклоне 5 % длина = высота подъёма × 20.")
    if p.ramp_rise_m is not None and p.ramp_rise_m >= 0.8:
        f.append(Finding("RAMP-RISE", "Высота подъёма пандуса", WARNING, _fmt(p.ramp_rise_m),
                         "при 0,8 м и более — подъёмное устройство", ["MGN-4.3.2.20"],
                         f"При высоте подъёма {_fmt(p.ramp_rise_m)} пандус следует заменять или дополнять "
                         "подъёмным устройством.", "Предусмотреть подъёмную платформу или лифт."))
    if p.ramp_width_m is not None:
        _min(f, "RAMP-WIDTH", "Ширина пандуса", p.ramp_width_m, 1.2, ["MGN-4.3.2.22"],
             advice="Расширить пандус до 1,2 м.")
    if p.ramp_flight_length_m is not None:
        _max(f, "RAMP-FLIGHT", "Длина марша пандуса между площадками", p.ramp_flight_length_m, 9.0,
             ["MGN-4.3.2.21"], advice="Добавить промежуточную горизонтальную площадку 1,2 × 1,5 м.")
    if p.entrance_door_width_m is not None:
        _min(f, "DOOR-MGN", "Ширина входной двери, доступной для МГН", p.entrance_door_width_m, 0.9,
             ["MGN-4.3.2.4"], advice="Заменить дверной блок: 0,9 м в свету.")
    if p.threshold_height_m is not None:
        _max(f, "THRESHOLD", "Высота порога входной двери", p.threshold_height_m, 0.014, ["MGN-4.3.2.5"],
             advice="Убрать порог или понизить его до 14 мм.")
    if p.mgn_corridor_width_m is not None:
        _min(f, "CORRIDOR-MGN", "Ширина коридора на путях движения МГН", p.mgn_corridor_width_m, 1.5,
             ["MGN-4.3.2.38"], advice="Расширить коридор до 1,5 м (1,8 м для встречного проезда двух колясок).")
    if p.parking_total is not None and p.parking_mgn is not None and p.parking_total > 0:
        req = 1 if p.parking_total <= 10 else -(-p.parking_total // 10)  # 10 %, округление вверх
        _min(f, "PARKING-MGN", f"Машино-места для МГН (всего мест {p.parking_total})", p.parking_mgn, req,
             ["MGN-4.3.1.6"], "мест", "Добавить места размером 3,66 × 5,38 м рядом со входом.")
    if p.parking_mgn_distance_m is not None:
        _max(f, "PARKING-DIST", "Расстояние от мест МГН до входа", p.parking_mgn_distance_m,
             100.0 if residential else 50.0, ["MGN-4.3.1.5"], advice="Перенести места МГН ближе ко входу.")

    # --- Инсоляция --------------------------------------------------------
    if p.insolation_hours is not None:
        req = 2.0 + (0.5 if p.insolation_interrupted else 0.0)
        title = "Продолжительность инсоляции квартир" + (" (прерывистая)" if p.insolation_interrupted else "")
        _min(f, "INSOLATION", title, p.insolation_hours, req, ["SAN-INSOL", "SAN-INSOL-BREAK"], "ч",
             "Изменить ориентацию/посадку здания, разрывы между корпусами или планировку квартир.")
        if p.insolation_interrupted and (p.floors or 0) < 9:
            f.append(Finding("INSOLATION-BREAK", "Прерывистая инсоляция", WARNING, f"{p.floors or '—'} эт.",
                             "допускается при 9 этажах и более или затесненной застройке", ["SAN-INSOL-BREAK"],
                             "Прерывистость инсоляции допускается в многоэтажной (9+ этажей) и затесненной застройке — "
                             "обоснуйте применимость."))
    if p.playground_insolation_hours is not None:
        _min(f, "INSOLATION-PLAYGROUND", "Инсоляция детской площадки", p.playground_insolation_hours, 3.0,
             ["SAN-INSOL-KIDS"], "ч", "Перенести площадку на незатенённую часть двора.")
    return f


def summarize(findings: list[Finding]) -> dict:
    return {
        "total": len(findings),
        "ok": sum(1 for x in findings if x.status == OK),
        "violation": sum(1 for x in findings if x.status == VIOLATION),
        "warning": sum(1 for x in findings if x.status == WARNING),
    }
