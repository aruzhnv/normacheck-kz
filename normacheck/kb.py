"""Загрузка базы знаний норм РК (data/norms.json)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_KB_PATH = DATA_DIR / "norms.json"


@dataclass(frozen=True)
class Norm:
    id: str
    doc: str
    clause: str
    topic: str
    text: str
    keywords: tuple[str, ...] = field(default_factory=tuple)
    status: str = "to_verify"

    @property
    def ref(self) -> str:
        """Короткая ссылка вида «СП РК 3.06-101-2012*, п. 4.3.2.30»."""
        return f"{self.doc}, {self.clause}"

    @property
    def verified(self) -> bool:
        return self.status == "verified"

    def search_text(self) -> str:
        kw = " ".join(self.keywords)
        # ключевые слова дублируем, чтобы повысить их вес при поиске
        return f"{self.topic}. {self.text} {kw} {kw}"


class KnowledgeBase:
    def __init__(self, path: Path | str = DEFAULT_KB_PATH, raw: dict | None = None):
        """Нормы берутся из словаря raw (например, из базы данных) или из JSON-файла path."""
        if raw is None:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.meta: dict = raw.get("meta", {})
        self.documents: dict[str, dict] = {d["code"]: d for d in raw.get("documents", [])}
        self.norms: list[Norm] = [
            Norm(
                id=n["id"],
                doc=n["doc"],
                clause=n["clause"],
                topic=n["topic"],
                text=n["text"],
                keywords=tuple(n.get("keywords", [])),
                status=n.get("status", "to_verify"),
            )
            for n in raw["norms"]
        ]
        self._by_id = {n.id: n for n in self.norms}
        if len(self._by_id) != len(self.norms):
            raise ValueError("В базе норм есть повторяющиеся id")

    def __len__(self) -> int:
        return len(self.norms)

    def get(self, norm_id: str) -> Norm | None:
        return self._by_id.get(norm_id)

    def doc_url(self, doc_code: str) -> str | None:
        d = self.documents.get(doc_code)
        return d.get("url") if d else None

    def topics(self) -> list[str]:
        return sorted({n.topic.split(",")[0] for n in self.norms})
