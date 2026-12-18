"""База данных NormaCheck KZ.

Что хранится:
  norms      — пункты норм (при первом запуске копируются из data/norms.json)
  checks     — каждая проверка проекта: параметры, итоги, заключение ИИ
  findings   — замечания каждой проверки (связь check_id → checks.id)
  questions  — вопросы пользователей и ответы ассистента
  feedback   — оценки 👍/👎

Подключение задаётся переменной DATABASE_URL (Streamlit Secrets или окружение):
  postgresql://...  — облачный Postgres (Supabase, Neon) — данные сохраняются навсегда;
  не задана         — локальный файл SQLite data/normacheck.db (удобно для разработки).

Таблицы описаны через SQLAlchemy Core, поэтому один и тот же код работает и с SQLite, и с Postgres.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text,
                        create_engine, delete, func, insert, inspect, select, text)
from sqlalchemy.engine import Engine

from .rules import Finding, ProjectParams, VIOLATION, WARNING, OK

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SQLITE_PATH = DATA_DIR / "normacheck.db"

metadata = MetaData()

norms_t = Table(
    "norms", metadata,
    Column("id", String(64), primary_key=True),
    Column("doc", String(255), nullable=False),
    Column("clause", String(128), nullable=False),
    Column("topic", String(255), nullable=False),
    Column("text", Text, nullable=False),
    Column("keywords", Text, default="[]"),          # JSON-список
    Column("status", String(16), default="to_verify"),
    Column("added_at", DateTime(timezone=True)),
)

documents_t = Table(
    "documents", metadata,
    Column("code", String(255), primary_key=True),
    Column("title", Text),
    Column("url", Text),
)

users_t = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(32), nullable=False, unique=True),
    Column("display_name", String(64)),
    Column("password_hash", String(128), nullable=False),   # PBKDF2-SHA256, пароль в открытом виде не хранится
    Column("salt", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

checks_t = Table(
    "checks", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=True, index=True),   # владелец проверки; пусто — гостевая проверка
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("project", String(255), nullable=False, index=True),
    Column("params", Text, nullable=False),          # JSON параметров проекта
    Column("total", Integer, nullable=False),
    Column("violations", Integer, nullable=False),
    Column("warnings", Integer, nullable=False),
    Column("ok", Integer, nullable=False),
    Column("score", Float, nullable=False),          # индекс соответствия, %
    Column("conclusion", Text, default=""),
)

findings_t = Table(
    "findings", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("check_id", Integer, ForeignKey("checks.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("rule_id", String(64), nullable=False),
    Column("title", String(255), nullable=False),
    Column("status", String(16), nullable=False),
    Column("actual", String(255)),
    Column("required", String(255)),
    Column("norm_ids", Text),                        # JSON-список id норм
    Column("message", Text),
    Column("advice", Text),
)

questions_t = Table(
    "questions", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("question", Text, nullable=False),
    Column("answer", Text),
    Column("sources", Text),                         # JSON-список id норм
)

meta_t = Table(
    "meta", metadata,
    Column("key", String(64), primary_key=True),
    Column("value", Text),
)

feedback_t = Table(
    "feedback", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("kind", String(32)),
    Column("query", Text),
    Column("answer", Text),
    Column("mark", String(8)),
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def compliance_score(total: int, violations: int, warnings: int) -> float:
    """Индекс соответствия 0–100 %: нарушение — минус 1 балл, «уточнить» — минус 0,5."""
    if not total:
        return 0.0
    return round(100.0 * (total - violations - 0.5 * warnings) / total, 1)


class Database:
    def __init__(self, url: str | None = None):
        url = (url or "").strip()
        if not url:
            DATA_DIR.mkdir(exist_ok=True)
            url = f"sqlite:///{SQLITE_PATH}"
        if url.startswith("postgres://"):  # старый формат строки у некоторых хостингов
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):  # явно указываем драйвер psycopg2 (SQLAlchemy 2.1 по умолчанию ищет psycopg 3)
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
        self.url = url
        self.kind = "PostgreSQL" if url.startswith("postgresql") else "SQLite"
        # не ждать бесконечно, если база недоступна; Supabase требует шифрованное соединение
        connect_args = {"connect_timeout": 10, "sslmode": "require"} if url.startswith("postgresql") else {}
        self.engine: Engine = create_engine(url, pool_pre_ping=True, future=True, connect_args=connect_args)
        metadata.create_all(self.engine)
        self._migrate()

    def _migrate(self) -> None:
        """Обновить структуру базы, созданной прежней версией (новые столбцы не добавляются через create_all)."""
        cols = {c["name"] for c in inspect(self.engine).get_columns("checks")}
        if "user_id" not in cols:
            with self.engine.begin() as con:
                con.execute(text("ALTER TABLE checks ADD COLUMN user_id INTEGER"))

    # ------------------------------------------------------------ подключение
    @classmethod
    def from_env(cls, secrets: dict | None = None) -> "Database":
        url = (secrets or {}).get("DATABASE_URL") or os.environ.get("DATABASE_URL")
        return cls(url)

    # ------------------------------------------------------------ нормы
    def seed_norms(self, json_path: Path) -> int:
        """Если таблица норм пустая — заполнить её из norms.json. Возвращает число добавленных пунктов."""
        with self.engine.begin() as con:
            if con.execute(select(func.count()).select_from(norms_t)).scalar_one():
                return 0
            raw = json.loads(Path(json_path).read_text(encoding="utf-8"))
            docs = [{"code": d["code"], "title": d.get("title"), "url": d.get("url")}
                    for d in raw.get("documents", [])]
            if docs:
                con.execute(insert(documents_t), docs)
            rows = [{"id": n["id"], "doc": n["doc"], "clause": n["clause"], "topic": n["topic"],
                     "text": n["text"], "keywords": json.dumps(n.get("keywords", []), ensure_ascii=False),
                     "status": n.get("status", "to_verify"), "added_at": _now()} for n in raw["norms"]]
            con.execute(insert(norms_t), rows)
            return len(rows)

    def sync_norms(self, json_path: Path) -> int:
        """Если версия norms.json новее записанной в базе — обновить пункты из файла.

        Пункты с теми же id обновляются (текст, статус, пункт, документ), новые добавляются;
        нормы, добавленные вручную через сайт, не трогаются. Возвращает число обновлённых/добавленных пунктов.
        """
        raw = json.loads(Path(json_path).read_text(encoding="utf-8"))
        version = str(raw.get("meta", {}).get("version", ""))
        with self.engine.begin() as con:
            row = con.execute(select(meta_t.c.value).where(meta_t.c.key == "norms_version")).first()
            if row is not None and row.value == version:
                return 0
            existing_docs = {r.code for r in con.execute(select(documents_t.c.code))}
            for d in raw.get("documents", []):
                vals = {"title": d.get("title"), "url": d.get("url")}
                if d["code"] in existing_docs:
                    con.execute(documents_t.update().where(documents_t.c.code == d["code"]).values(**vals))
                else:
                    con.execute(insert(documents_t).values(code=d["code"], **vals))
            existing = {r.id for r in con.execute(select(norms_t.c.id))}
            n = 0
            for x in raw["norms"]:
                vals = {"doc": x["doc"], "clause": x["clause"], "topic": x["topic"], "text": x["text"],
                        "keywords": json.dumps(x.get("keywords", []), ensure_ascii=False),
                        "status": x.get("status", "to_verify")}
                if x["id"] in existing:
                    con.execute(norms_t.update().where(norms_t.c.id == x["id"]).values(**vals))
                else:
                    con.execute(insert(norms_t).values(id=x["id"], added_at=_now(), **vals))
                n += 1
            if row is None:
                con.execute(insert(meta_t).values(key="norms_version", value=version))
            else:
                con.execute(meta_t.update().where(meta_t.c.key == "norms_version").values(value=version))
        return n

    def load_kb_raw(self) -> dict:
        """Нормы в том же формате, что и norms.json, — для KnowledgeBase."""
        with self.engine.connect() as con:
            norms = [dict(r._mapping) for r in con.execute(select(norms_t).order_by(norms_t.c.added_at, norms_t.c.id))]
            docs = [dict(r._mapping) for r in con.execute(select(documents_t))]
        for n in norms:
            n["keywords"] = json.loads(n.get("keywords") or "[]")
            n.pop("added_at", None)
        return {"meta": {"source": self.kind}, "documents": docs, "norms": norms}

    def add_norm(self, norm_id: str, doc: str, clause: str, topic: str, text: str,
                 keywords: list[str], status: str = "to_verify") -> None:
        with self.engine.begin() as con:
            if con.execute(select(norms_t.c.id).where(norms_t.c.id == norm_id)).first():
                raise ValueError(f"Норма с id «{norm_id}» уже есть в базе")
            con.execute(insert(norms_t).values(
                id=norm_id, doc=doc, clause=clause, topic=topic, text=text,
                keywords=json.dumps(keywords, ensure_ascii=False), status=status, added_at=_now()))

    # ------------------------------------------------------------ проверки
    def save_check(self, params: ProjectParams, findings: list[Finding], conclusion: str = "",
                   user_id: int | None = None) -> int:
        total = len(findings)
        v = sum(1 for f in findings if f.status == VIOLATION)
        w = sum(1 for f in findings if f.status == WARNING)
        ok = sum(1 for f in findings if f.status == OK)
        with self.engine.begin() as con:
            check_id = con.execute(insert(checks_t).values(
                created_at=_now(), project=(params.name or "Проект").strip(), user_id=user_id,
                params=json.dumps(params.to_dict(), ensure_ascii=False),
                total=total, violations=v, warnings=w, ok=ok,
                score=compliance_score(total, v, w), conclusion=conclusion or "",
            )).inserted_primary_key[0]
            if findings:
                con.execute(insert(findings_t), [{
                    "check_id": check_id, "rule_id": f.rule_id, "title": f.title, "status": f.status,
                    "actual": f.actual, "required": f.required,
                    "norm_ids": json.dumps(f.norm_ids, ensure_ascii=False),
                    "message": f.message, "advice": f.advice} for f in findings])
        return int(check_id)

    def update_conclusion(self, check_id: int, conclusion: str) -> None:
        with self.engine.begin() as con:
            con.execute(checks_t.update().where(checks_t.c.id == check_id).values(conclusion=conclusion))

    @staticmethod
    def _owner(user_id: int | None):
        """Свои проверки для вошедшего пользователя, гостевые — для гостя."""
        return checks_t.c.user_id == user_id if user_id is not None else checks_t.c.user_id.is_(None)

    def projects(self, user_id: int | None = None) -> list[dict]:
        """Проекты с числом проверок и датой последней — для выпадающего списка."""
        q = (select(checks_t.c.project, func.count().label("n"), func.max(checks_t.c.created_at).label("last"))
             .where(self._owner(user_id))
             .group_by(checks_t.c.project).order_by(func.max(checks_t.c.created_at).desc()))
        with self.engine.connect() as con:
            return [dict(r._mapping) for r in con.execute(q)]

    def checks_of(self, project: str, user_id: int | None = None) -> list[dict]:
        q = (select(checks_t.c.id, checks_t.c.created_at, checks_t.c.total, checks_t.c.violations,
                    checks_t.c.warnings, checks_t.c.ok, checks_t.c.score)
             .where(checks_t.c.project == project, self._owner(user_id))
             .order_by(checks_t.c.created_at, checks_t.c.id))
        with self.engine.connect() as con:
            return [dict(r._mapping) for r in con.execute(q)]

    def load_check(self, check_id: int) -> tuple[ProjectParams, list[Finding], str] | None:
        with self.engine.connect() as con:
            row = con.execute(select(checks_t).where(checks_t.c.id == check_id)).first()
            if row is None:
                return None
            frows = con.execute(select(findings_t).where(findings_t.c.check_id == check_id)
                                .order_by(findings_t.c.id)).all()
        params = ProjectParams.from_dict(json.loads(row.params))
        findings = [Finding(rule_id=r.rule_id, title=r.title, status=r.status, actual=r.actual or "",
                            required=r.required or "", norm_ids=json.loads(r.norm_ids or "[]"),
                            message=r.message or "", advice=r.advice or "") for r in frows]
        return params, findings, row.conclusion or ""

    def delete_project(self, project: str) -> None:
        with self.engine.begin() as con:
            ids = [r.id for r in con.execute(select(checks_t.c.id).where(checks_t.c.project == project))]
            if ids:
                con.execute(delete(findings_t).where(findings_t.c.check_id.in_(ids)))
                con.execute(delete(checks_t).where(checks_t.c.id.in_(ids)))

    @staticmethod
    def diff(old: list[Finding], new: list[Finding]) -> dict[str, list[Finding]]:
        """Что изменилось между двумя проверками: исправлено, появилось, осталось."""
        old_bad = {f.rule_id: f for f in old if f.status == VIOLATION}
        new_bad = {f.rule_id: f for f in new if f.status == VIOLATION}
        new_by_id = {f.rule_id: f for f in new}
        fixed = [new_by_id.get(rid, f) for rid, f in old_bad.items() if rid not in new_bad]
        return {
            "fixed": fixed,
            "new": [f for rid, f in new_bad.items() if rid not in old_bad],
            "left": [f for rid, f in new_bad.items() if rid in old_bad],
        }

    # ------------------------------------------------------------ пользователи
    USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,32}$")
    ITERATIONS = 260_000

    @classmethod
    def _hash(cls, password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), cls.ITERATIONS).hex()

    def register(self, username: str, password: str, display_name: str = "") -> dict:
        """Новый пользователь. ValueError с причиной, если логин занят или данные не подходят."""
        username = (username or "").strip().lower()
        if not self.USERNAME_RE.match(username):
            raise ValueError("bad_username")
        if len(password or "") < 6:
            raise ValueError("short_password")
        salt = secrets.token_hex(16)
        with self.engine.begin() as con:
            if con.execute(select(users_t.c.id).where(users_t.c.username == username)).first():
                raise ValueError("taken")
            uid = con.execute(insert(users_t).values(
                username=username, display_name=(display_name or "").strip()[:64] or username,
                password_hash=self._hash(password, salt), salt=salt, created_at=_now())).inserted_primary_key[0]
        return {"id": int(uid), "username": username, "display_name": (display_name or "").strip()[:64] or username}

    def login(self, username: str, password: str) -> dict | None:
        username = (username or "").strip().lower()
        with self.engine.connect() as con:
            row = con.execute(select(users_t).where(users_t.c.username == username)).first()
        if row is None:
            self._hash(password or "", secrets.token_hex(16))  # одинаковое время ответа для несуществующего логина
            return None
        if not hmac.compare_digest(self._hash(password or "", row.salt), row.password_hash):
            return None
        return {"id": int(row.id), "username": row.username, "display_name": row.display_name or row.username}

    def ensure_user(self, username: str, password: str, display_name: str = "") -> None:
        """Создать пользователя, если его ещё нет (демо-аккаунт для комиссии)."""
        try:
            self.register(username, password, display_name)
        except ValueError:
            pass

    def user_stats(self, user_id: int) -> dict:
        with self.engine.connect() as con:
            n = con.execute(select(func.count()).select_from(checks_t).where(checks_t.c.user_id == user_id)).scalar_one()
            p = con.execute(select(func.count(func.distinct(checks_t.c.project)))
                            .where(checks_t.c.user_id == user_id)).scalar_one()
        return {"checks": n, "projects": p}

    # ------------------------------------------------------------ вопросы и оценки
    def log_question(self, question: str, answer: str, sources: list[str]) -> None:
        with self.engine.begin() as con:
            con.execute(insert(questions_t).values(created_at=_now(), question=question, answer=answer,
                                                   sources=json.dumps(sources, ensure_ascii=False)))

    def log_feedback(self, kind: str, query: str, answer: str, mark: str) -> None:
        with self.engine.begin() as con:
            con.execute(insert(feedback_t).values(created_at=_now(), kind=kind, query=query,
                                                  answer=(answer or "")[:2000], mark=mark))

    # ------------------------------------------------------------ статистика
    def stats(self) -> dict:
        with self.engine.connect() as con:
            n_checks = con.execute(select(func.count()).select_from(checks_t)).scalar_one()
            n_projects = con.execute(select(func.count(func.distinct(checks_t.c.project)))).scalar_one()
            n_questions = con.execute(select(func.count()).select_from(questions_t)).scalar_one()
            avg_score = con.execute(select(func.avg(checks_t.c.score))).scalar()
            marks = Counter(r.mark for r in con.execute(select(feedback_t.c.mark)))
            top = con.execute(
                select(findings_t.c.title, func.count().label("n"))
                .where(findings_t.c.status == VIOLATION)
                .group_by(findings_t.c.title).order_by(func.count().desc()).limit(7)).all()
            per_day = con.execute(select(checks_t.c.created_at)).scalars().all()
        days = Counter(d.date().isoformat() for d in per_day if d is not None)
        good, bad = marks.get("good", 0), marks.get("bad", 0)
        return {
            "checks": n_checks, "projects": n_projects, "questions": n_questions,
            "avg_score": round(float(avg_score), 1) if avg_score is not None else None,
            "good": good, "bad": bad,
            "good_share": round(100 * good / (good + bad)) if good + bad else None,
            "top_violations": [(r.title, r.n) for r in top],
            "per_day": sorted(days.items()),
        }
