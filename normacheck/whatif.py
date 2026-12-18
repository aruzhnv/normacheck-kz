"""Режим «Что если»: меняем нарушенные параметры ползунками и сразу видим, как меняется проверка.

Для каждого правила известно, какое поле проекта оно проверяет и в каком диапазоне его разумно двигать.
Проверку выполняют те же правила (rules.check_project), поэтому результат совпадает с обычной проверкой.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, fields

from .rules import VIOLATION, WARNING, Finding, ProjectParams, check_project


_FIELD_TYPES = {f.name: f.type for f in fields(ProjectParams)}


@dataclass(frozen=True)
class Knob:
    field: str        # поле ProjectParams (или "room:<индекс>" для площади помещения)
    label: str        # подпись (русская, переводится в интерфейсе)
    lo: float
    hi: float
    step: float
    kind: str = "float"   # float | int | bool


KNOBS: dict[str, Knob] = {
    "CORRIDOR-WIDTH": Knob("corridor_width_m", "Ширина внекв. коридора, м", 0.8, 2.5, 0.05),
    "STAIR-WIDTH": Knob("stair_width_m", "Ширина марша, м", 0.8, 1.8, 0.05),
    "STAIR-SLOPE": Knob("stair_slope_x", "Уклон марша 1 : x", 1.0, 2.5, 0.05),
    "STAIR-GAP": Knob("stair_gap_mm", "Зазор между маршами, мм", 0, 200, 5),
    "EXIT-WIDTH": Knob("exit_width_m", "Ширина эвак. выхода, м", 0.6, 2.0, 0.05),
    "EXIT-HEIGHT": Knob("exit_height_m", "Высота эвак. выхода, м", 1.6, 2.6, 0.05),
    "BALCONY-WALL": Knob("balcony_blind_wall_m", "Глухой простенок балкона, м", 0.0, 2.0, 0.05),
    "LIFT-CABIN": Knob("lift_cabin_max_side_mm", "Больший размер кабины лифта, мм", 900, 2600, 50, "int"),
    "RAMP-SLOPE": Knob("ramp_slope_percent", "Уклон пандуса, %", 1.0, 15.0, 0.5),
    "RAMP-WIDTH": Knob("ramp_width_m", "Ширина пандуса, м", 0.8, 2.5, 0.05),
    "RAMP-FLIGHT": Knob("ramp_flight_length_m", "Длина марша пандуса, м", 2.0, 15.0, 0.5),
    "DOOR-MGN": Knob("entrance_door_width_m", "Ширина входной двери, м", 0.6, 1.6, 0.05),
    "THRESHOLD": Knob("threshold_height_m", "Высота порога, м", 0.0, 0.05, 0.001),
    "CORRIDOR-MGN": Knob("mgn_corridor_width_m", "Ширина коридора для МГН, м", 0.8, 2.5, 0.05),
    "PARKING-MGN": Knob("parking_mgn", "Из них для МГН", 0, 30, 1, "int"),
    "PARKING-DIST": Knob("parking_mgn_distance_m", "От мест МГН до входа, м", 0, 250, 5),
    "INSOLATION": Knob("insolation_hours", "Инсоляция квартир, ч", 0.0, 6.0, 0.25),
    "INSOLATION-PLAYGROUND": Knob("playground_insolation_hours", "Инсоляция детской площадки, ч", 0.0, 8.0, 0.25),
    "HEIGHT-ROOM": Knob("ceiling_height_m", "Высота жилых комнат, м", 2.2, 3.6, 0.05),
    "HEIGHT-HALL": Knob("hall_height_m", "Высота внутрикв. коридоров, м", 1.8, 3.0, 0.05),
    "EMERGENCY-EXIT": Knob("has_emergency_exits", "Аварийные выходы из квартир", 0, 1, 1, "bool"),
    "LIFT-REQUIRED": Knob("has_lift", "Лифт", 0, 1, 1, "bool"),
    "ROOF-FENCE": Knob("roof_fence", "Ограждение кровли", 0, 1, 1, "bool"),
}


def room_label(p: ProjectParams, i: int) -> str:
    r = p.rooms[i]
    return f"{r.apartment}, {r.name or r.type}"


def knobs_for(p: ProjectParams, findings: list[Finding]) -> list[tuple[str, Knob, Finding]]:
    """Ползунки для нарушений и пунктов «уточнить» (по одному на параметр)."""
    out, seen = [], set()
    for f in findings:
        if f.status not in (VIOLATION, WARNING):
            continue
        if f.rule_id.startswith("ROOM-"):
            for i, r in enumerate(p.rooms):
                key = f"room:{i}"
                if key not in seen and room_label(p, i) in f.title:
                    seen.add(key)
                    out.append((key, Knob(key, f"Площадь, м² — {room_label(p, i)}", 3.0, 40.0, 0.1), f))
            continue
        k = KNOBS.get(f.rule_id)
        if k and k.field not in seen and (k.kind == "bool" or getattr(p, k.field) is not None):
            seen.add(k.field)
            out.append((k.field, k, f))
    return out


def current(p: ProjectParams, key: str):
    if key.startswith("room:"):
        return p.rooms[int(key.split(":")[1])].area_m2
    return getattr(p, key)


def apply(p: ProjectParams, changes: dict) -> ProjectParams:
    """Копия проекта с изменёнными значениями."""
    q = copy.deepcopy(p)
    for key, val in changes.items():
        if key.startswith("room:"):
            q.rooms[int(key.split(":")[1])].area_m2 = float(val)
        else:
            typ = str(_FIELD_TYPES.get(key, ""))  # приводим к типу поля: форма проверки различает int и float
            if "bool" in typ:
                val = bool(val)
            elif "int" in typ:
                val = int(round(float(val)))
            elif "float" in typ:
                val = float(val)
            setattr(q, key, val)
    return q


def simulate(p: ProjectParams, changes: dict) -> tuple[ProjectParams, list[Finding]]:
    q = apply(p, changes)
    return q, check_project(q)
