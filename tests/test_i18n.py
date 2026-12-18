"""Тесты перевода интерфейса."""
from normacheck import i18n


def test_ui_strings():
    assert i18n.t("Проверка", "kk") == "Тексеру"
    assert i18n.t("Проверка", "en") == "Check"
    assert i18n.t("Проверка", "ru") == "Проверка"
    assert "Version 3" in i18n.t("Версия {v} загружена — см. разделы «Проверка» и «Отчёт».", "en", v="3").replace("Version 3", "Version 3")


def test_long_keys_have_russian_text():
    assert "пояснительную записку" in i18n.t("HERO_TEXT", "ru")


def test_findings_translation():
    assert i18n.title("Ширина внеквартирного коридора (длина 22 м)", "en") == "Common corridor width (length 22 m)"
    assert i18n.value("не менее 1,4 м", "en") == "≥ 1.4 m"
    assert i18n.title("Уклон пандуса", "ru") == "Уклон пандуса"
