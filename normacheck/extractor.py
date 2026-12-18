"""Извлечение параметров проекта из текста пояснительной записки.

Основной путь — языковая модель (понимает свободный текст и таблицы).
Запасной путь — регулярные выражения, чтобы демонстрация работала и без интернета.
"""
from __future__ import annotations

import io
import re

from . import prompts
from .llm import LLM, LLMError
from .rules import ProjectParams, Room

NUM = r"(\d+(?:[.,]\d+)?)"


def read_file(name: str, data: bytes) -> str:
    """Текст из PDF, DOCX или TXT."""
    lower = name.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if lower.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)
    for enc in ("utf-8", "cp1251"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _f(s: str) -> float:
    return float(s.replace(",", "."))


def _find(text: str, pattern: str) -> float | None:
    m = re.search(pattern, text, re.I | re.S)
    return _f(m.group(1)) if m else None


def _flag(text: str, yes: str, no: str) -> bool | None:
    if re.search(no, text, re.I):
        return False
    if re.search(yes, text, re.I):
        return True
    return None


def extract_regex(text: str) -> ProjectParams:
    t = text.replace("\xa0", " ")
    gap = r"[^.\d\n]{0,60}?"
    p = ProjectParams()
    m = re.search(r"(?:объект|наименование)[^:\n]*:\s*(.+)", t, re.I)
    if m:
        p.name = m.group(1).strip()[:120]
    if re.search(r"общественн", t, re.I) and not re.search(r"жил", t, re.I):
        p.building_type = "общественный"
    v = _find(t, r"(?:этажность|количество этажей|число этажей)" + gap + NUM) or _find(t, NUM + r"\s*-?\s*этажн")
    p.floors = int(v) if v else None
    p.building_height_m = _find(t, r"высота здания" + gap + NUM + r"\s*м")
    p.top_floor_level_m = _find(t, r"отметк\w+ пола верхнего" + gap + r"\+?" + NUM)
    m = re.search(r"подрайон\w*\s*[-–:]?\s*(I{1,3}V?[А-ГA-D]|IV[А-ГA-D])", t)
    if m:
        p.climate_subregion = m.group(1)
    p.latitude = _find(t, NUM + r"\s*°\s*с\.?\s*ш")
    p.ceiling_height_m = _find(t, r"высота (?:жилых )?(?:помещений|комнат|этажа в чистоте)" + gap + NUM + r"\s*м")
    p.corridor_width_m = _find(t, r"ширина (?:внеквартирн\w+|общ\w+|межквартирн\w+)? ?коридор\w*" + gap + NUM + r"\s*м")
    p.corridor_length_m = _find(t, r"длин\w+ (?:внеквартирн\w+ |общ\w+ )?коридор\w*" + gap + NUM + r"\s*м")
    if re.search(r"коридорн\w+ тип", t, re.I):
        p.stair_type = "коридорный"
    elif re.search(r"секционн", t, re.I):
        p.stair_type = "секционный"
    p.stair_width_m = _find(t, r"ширина (?:лестничн\w+ )?марш\w*" + gap + NUM + r"\s*м")
    p.stair_slope_x = _find(t, r"уклон (?:лестни\w+|марш\w+)" + gap + r"1\s*:\s*" + NUM)
    p.stair_gap_mm = _find(t, r"зазор между маршами" + gap + NUM + r"\s*мм")
    v = _find(t, NUM + r"\s*лестничн\w+ клет") or _find(t, r"лестничн\w+ клет\w+" + gap + NUM + r"\s*шт")
    if v:
        p.staircases_count = int(v)
    elif re.search(r"одн\w+ лестничн\w+ клет", t, re.I):
        p.staircases_count = 1
    p.exit_width_m = _find(t, r"ширина (?:эвакуационн\w+ )?(?:выход\w*|двер\w+ выход\w*)" + gap + NUM + r"\s*м")
    p.exit_height_m = _find(t, r"высота (?:эвакуационн\w+ )?выход\w*" + gap + NUM + r"\s*м")
    p.apartments_area_per_floor_m2 = _find(t, r"площадь квартир на этаже" + gap + NUM)
    p.has_emergency_exits = _flag(t, r"аварийн\w+ выход\w*[^.\n]{0,30}?(?:предусмотрен|имеются|есть)",
                                  r"аварийн\w+ выход\w*[^.\n]{0,30}?(?:не предусмотрен|отсутству)")
    p.balcony_blind_wall_m = _find(t, r"простен\w+" + gap + NUM + r"\s*м")
    p.has_lift = _flag(t, r"лифт\w*", r"(?:без лифт|лифт\w* (?:не предусмотрен|отсутству))")
    p.lift_cabin_max_side_mm = _find(t, r"кабин\w+" + r"[^.\n]{0,60}?\b" + r"(\d{4})\s*мм")
    p.roof_slope_percent = _find(t, r"уклон кровли" + gap + NUM + r"\s*%")
    p.roof_fence = _flag(t, r"огражден\w+ кровли|парапет", r"(?:без ограждени\w+ кровли|огражден\w+ кровли (?:не предусмотрен|отсутству))")
    p.ramp_slope_percent = _find(t, r"уклон\w* пандус\w*" + gap + NUM + r"\s*%")
    if p.ramp_slope_percent is None:
        x = _find(t, r"уклон\w* пандус\w*" + gap + r"1\s*:\s*" + NUM)
        p.ramp_slope_percent = round(100 / x, 2) if x else None
    p.ramp_rise_m = _find(t, r"высот\w+ подъ[её]ма" + gap + NUM + r"\s*м")
    p.ramp_width_m = _find(t, r"ширин\w+ пандус\w*" + gap + NUM + r"\s*м")
    p.entrance_door_width_m = _find(t, r"ширин\w+ входн\w+ двер\w+" + gap + NUM + r"\s*м")
    v = _find(t, r"порог\w*" + gap + NUM + r"\s*мм")
    p.threshold_height_m = v / 1000 if v is not None else _find(t, r"порог\w*" + gap + NUM + r"\s*м\b")
    v = _find(t, r"(?:всего |общее число )?(?:машино-?мест|парковочн\w+ мест)\w*" + gap + NUM)
    p.parking_total = int(v) if v else None
    v = _find(t, r"для (?:МГН|инвалидов)" + gap + NUM + r"\s*(?:машино-?мест|мест)") or \
        _find(t, NUM + r"\s*(?:машино-?)?мест\w*\s*для (?:МГН|инвалидов)")
    p.parking_mgn = int(v) if v else None
    p.insolation_hours = _find(t, r"инсоляци\w+ (?:квартир|жилых помещений)?" + gap + NUM + r"\s*ч")
    if re.search(r"прерывист", t, re.I):
        p.insolation_interrupted = True
    p.playground_insolation_hours = _find(t, r"инсоляци\w+ (?:детск\w+|игров\w+) площад\w+" + gap + NUM + r"\s*ч")

    # экспликация: «Спальня — 7,6 м2», «Кухня: 6,9 м²», в т.ч. в строках таблиц
    apartment, rooms_n = "кв. 1", 1
    for line in t.splitlines():
        m = re.search(r"(\d)\s*-?\s*комнатн\w+ квартир\w*|квартир\w+ тип\w*\s*([\wА-Яа-я\d]+)", line, re.I)
        if m and m.group(1):
            rooms_n = int(m.group(1))
            apartment = f"{rooms_n}-комн. квартира"
        m = re.search(r"(общая (?:жилая )?комната|гостиная|спальня|кухня-ниша|кухня-столовая|кухня)"
                      r"[^\d\n]{0,25}" + NUM + r"\s*(?:м2|м²|кв\.?\s*м)", line, re.I)
        if m:
            kind = m.group(1).lower()
            rtype = ("общая комната" if "общ" in kind or "гостин" in kind else
                     "спальня" if "спальн" in kind else
                     "кухня-ниша" if "ниш" in kind else
                     "кухня-столовая (кухонная зона)" if "столов" in kind else "кухня")
            persons = 2 if re.search(r"(?:на двоих|на двух|2 чел)", line, re.I) else 1
            p.rooms.append(Room(apartment, rooms_n, m.group(1).capitalize(), rtype, _f(m.group(2)), persons))
    return p


def _fill_gaps(params: ProjectParams, backup: ProjectParams) -> int:
    """Поля, которые модель пропустила, берём из разбора по шаблонам (он тоже читает только текст записки)."""
    from dataclasses import fields as dc_fields

    added = 0
    for f in dc_fields(params):
        if f.name in {"name", "building_type", "rooms"}:
            continue
        if getattr(params, f.name) is None and getattr(backup, f.name) is not None:
            setattr(params, f.name, getattr(backup, f.name))
            added += 1
    params.rooms = [r for r in params.rooms if r.area_m2]
    # если ответ модели оборвался на экспликации, шаблонный разбор находит больше помещений
    if len(backup.rooms) > len(params.rooms):
        added += len(backup.rooms) - len(params.rooms)
        params.rooms = backup.rooms
    return added


def extract_params(text: str, llm: LLM) -> tuple[ProjectParams, str]:
    """Возвращает параметры и строку о том, каким способом они получены."""
    if llm.available:
        try:
            data = llm.chat_json(prompts.EXTRACT_SYSTEM.format(schema=prompts.EXTRACT_SCHEMA),
                                 "Текст документа:\n" + text[:24000])
            params = ProjectParams.from_dict(data)
            if params.filled_count() > 0:
                added = _fill_gaps(params, extract_regex(text))
                note = f"Параметры извлечены моделью {llm.label}"
                if added:
                    note += f" (ещё {added} дополнено разбором по шаблонам)"
                return params, note
        except LLMError as e:
            return extract_regex(text), f"{e}. Использован запасной разбор по шаблонам"
    return extract_regex(text), "Модель не подключена: использован разбор по шаблонам"


def prepare_drawing(name: str, data: bytes, max_side: int = 2000) -> tuple[bytes, str]:
    """Картинка для модели: PDF → первая страница в PNG; большие изображения уменьшаются."""
    from PIL import Image

    if name.lower().endswith(".pdf"):
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        img = pdf[0].render(scale=2.5).to_pil()
    else:
        img = Image.open(io.BytesIO(data))
    img = img.convert("RGB")
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), "image/png"


def extract_from_drawing(image: bytes, mime: str, llm: LLM, lang: str = "ru") -> tuple[ProjectParams, str]:
    """Параметры здания с чертежа (ИИ-зрение). Возвращает параметры и короткое описание увиденного."""
    from .i18n import AI_LANG

    data = llm.chat_image_json(prompts.DRAWING_SYSTEM.format(schema=prompts.EXTRACT_SCHEMA) + AI_LANG.get(lang, ""),
                               "Извлеки параметры здания с этого чертежа.", image, mime)
    seen = str(data.pop("_seen", "") or "")
    return ProjectParams.from_dict(data), seen


def merge_params(base: ProjectParams, extra: ProjectParams) -> tuple[ProjectParams, int]:
    """Дополнить проект данными с чертежа: заполняются только пустые поля, помещения — если их ещё нет."""
    import copy
    from dataclasses import fields as dc_fields

    out = copy.deepcopy(base)
    added = 0
    for f in dc_fields(out):
        if f.name in {"rooms", "building_type"}:
            continue
        if f.name == "name":
            if (out.name or "Проект") == "Проект" and extra.name and extra.name != "Проект":
                out.name = extra.name
            continue
        if getattr(out, f.name) is None and getattr(extra, f.name) is not None:
            setattr(out, f.name, getattr(extra, f.name))
            added += 1
    if not out.rooms and extra.rooms:
        out.rooms = [r for r in extra.rooms if r.area_m2]
        added += len(out.rooms)
    return out, added
