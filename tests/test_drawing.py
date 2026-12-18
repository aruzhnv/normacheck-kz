"""Тесты чтения чертежа: подготовка картинки, разбор ответа модели, слияние с проектом."""
import io
from pathlib import Path

from PIL import Image

from normacheck.extractor import extract_from_drawing, merge_params, prepare_drawing
from normacheck.rules import ProjectParams, Room

PLAN = Path(__file__).resolve().parent.parent / "data" / "examples" / "plan_example.png"


class FakeLLM:
    available = True

    def chat_image_json(self, system, text, image, mime, max_tokens=8000):
        assert "чертёж" in system and image[:4] == b"\x89PNG"
        return {"corridor_width_m": 1.3, "lift_cabin_max_side_mm": 1400, "_seen": "План этажа",
                "rooms": [{"apartment": "кв. 1", "apartment_rooms": 1, "name": "Кухня", "type": "кухня", "area_m2": 7.4}]}


def test_prepare_png_and_pdf():
    img, mime = prepare_drawing("plan.png", PLAN.read_bytes())
    assert mime == "image/png" and max(Image.open(io.BytesIO(img)).size) <= 2000
    buf = io.BytesIO()
    Image.open(PLAN).convert("RGB").save(buf, format="PDF")
    img2, _ = prepare_drawing("plan.pdf", buf.getvalue())
    assert Image.open(io.BytesIO(img2)).size[0] > 500


def test_extract_and_merge():
    img, mime = prepare_drawing("plan.png", PLAN.read_bytes())
    params, seen = extract_from_drawing(img, mime, FakeLLM())
    assert seen == "План этажа" and params.corridor_width_m == 1.3 and params.rooms[0].area_m2 == 7.4
    base = ProjectParams(name="Мой дом", corridor_width_m=1.5, rooms=[Room(area_m2=15.0)])
    merged, added = merge_params(base, params)
    assert merged.corridor_width_m == 1.5            # своё значение не затирается
    assert merged.lift_cabin_max_side_mm == 1400     # пустое поле заполнено
    assert len(merged.rooms) == 1 and added == 1
