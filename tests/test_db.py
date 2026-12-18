"""Тесты базы данных: сохранение проверок, история, сравнение версий, нормы."""
from pathlib import Path

import pytest

from normacheck.db import Database, compliance_score
from normacheck.kb import DEFAULT_KB_PATH, KnowledgeBase
from normacheck.rules import VIOLATION, ProjectParams, check_project


@pytest.fixture
def db(tmp_path: Path) -> Database:
    d = Database(f"sqlite:///{tmp_path / 'test.db'}")
    d.seed_norms(DEFAULT_KB_PATH)
    return d


def test_norms_seeded_once(db):
    kb_file = KnowledgeBase()
    kb_db = KnowledgeBase(raw=db.load_kb_raw())
    assert len(kb_db) == len(kb_file)
    assert db.seed_norms(DEFAULT_KB_PATH) == 0  # повторно не дублирует


def test_add_norm(db):
    db.add_norm("TEST-01", "СП РК тест", "п. 1", "Тест", "Текст требования", ["тест"])
    kb = KnowledgeBase(raw=db.load_kb_raw())
    assert kb.get("TEST-01").keywords == ("тест",)
    with pytest.raises(ValueError):
        db.add_norm("TEST-01", "СП РК тест", "п. 1", "Тест", "Дубль", [])


def test_save_and_load_check(db):
    p = ProjectParams(name="ЖК Тест", corridor_width_m=1.2, ramp_slope_percent=10.0)
    findings = check_project(p)
    cid = db.save_check(p, findings, "заключение")
    params, loaded, concl = db.load_check(cid)
    assert params.corridor_width_m == 1.2
    assert [f.rule_id for f in loaded] == [f.rule_id for f in findings]
    assert concl == "заключение"


def test_history_and_diff(db):
    bad = ProjectParams(name="ЖК Прогресс", corridor_width_m=1.2, ramp_slope_percent=10.0)
    good = ProjectParams(name="ЖК Прогресс", corridor_width_m=1.6, ramp_slope_percent=5.0)
    f1, f2 = check_project(bad), check_project(good)
    db.save_check(bad, f1)
    db.save_check(good, f2)
    hist = db.checks_of("ЖК Прогресс")
    assert len(hist) == 2
    assert hist[1]["violations"] < hist[0]["violations"]
    ch = Database.diff(f1, f2)
    assert len(ch["fixed"]) == sum(1 for f in f1 if f.status == VIOLATION)
    assert not ch["new"]


def test_stats(db):
    p = ProjectParams(name="А", ramp_slope_percent=10.0)
    db.save_check(p, check_project(p))
    db.log_question("уклон пандуса?", "ответ", ["MGN-RAMP-01"])
    db.log_feedback("qa", "уклон пандуса?", "ответ", "good")
    s = db.stats()
    assert s["checks"] == 1 and s["questions"] == 1 and s["good_share"] == 100
    assert s["top_violations"]


def test_score():
    assert compliance_score(10, 0, 0) == 100.0
    assert compliance_score(10, 5, 2) == 40.0
    assert compliance_score(0, 0, 0) == 0.0


def test_sync_norms_updates_changed_clauses(db, tmp_path):
    import json
    db.add_norm("USER-01", "СП РК тест", "п. 1", "Тест", "Своя норма", [])
    raw = json.loads(DEFAULT_KB_PATH.read_text(encoding="utf-8"))
    raw["meta"]["version"] = "99"
    raw["norms"][0]["text"] = "Обновлённый текст"
    f = tmp_path / "norms.json"
    f.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert db.sync_norms(f) == len(raw["norms"])
    kb = KnowledgeBase(raw=db.load_kb_raw())
    assert kb.get(raw["norms"][0]["id"]).text == "Обновлённый текст"
    assert kb.get("USER-01") is not None          # ручная норма сохранилась
    assert db.sync_norms(f) == 0                  # повторно не обновляет


def test_register_login_and_private_history(db):
    u = db.register("Aruzhan", "secret123", "Аружан")
    assert u["username"] == "aruzhan"
    assert db.login("aruzhan", "secret123")["id"] == u["id"]
    assert db.login("aruzhan", "wrong") is None
    assert db.login("nobody", "secret123") is None
    for bad, reason in [("ab", "bad_username"), ("aruzhan", "taken")]:
        try:
            db.register(bad, "secret123")
            raise AssertionError("должна быть ошибка")
        except ValueError as e:
            assert str(e) == reason
    p = ProjectParams(name="Мой дом", ramp_slope_percent=10.0)
    db.save_check(p, check_project(p), user_id=u["id"])
    db.save_check(ProjectParams(name="Гостевой", ramp_slope_percent=5.0), check_project(ProjectParams(ramp_slope_percent=5.0)))
    assert [x["project"] for x in db.projects(u["id"])] == ["Мой дом"]
    assert [x["project"] for x in db.projects()] == ["Гостевой"]
    assert db.checks_of("Мой дом") == [] and len(db.checks_of("Мой дом", u["id"])) == 1
    assert db.user_stats(u["id"]) == {"checks": 1, "projects": 1}


def test_migration_adds_user_id(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE checks (id INTEGER PRIMARY KEY, created_at TIMESTAMP, project TEXT, params TEXT, total INT, "
                "violations INT, warnings INT, ok INT, score REAL, conclusion TEXT)")
    con.commit(); con.close()
    d = Database(f"sqlite:///{path}")
    p = ProjectParams(name="X", ramp_slope_percent=10.0)
    d.save_check(p, check_project(p), user_id=None)
    assert len(d.projects()) == 1
