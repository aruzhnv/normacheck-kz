"""Оценка качества поиска по базе норм: доля вопросов, где нужный пункт попал в топ-1 и топ-3.

Запуск:  python scripts/evaluate.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from normacheck.kb import KnowledgeBase  # noqa: E402
from normacheck.retriever import NormRetriever  # noqa: E402

questions = json.loads((Path(__file__).resolve().parent.parent / "tests" / "eval_questions.json").read_text(encoding="utf-8"))
retriever = NormRetriever(KnowledgeBase())
top1 = top3 = 0
for item in questions:
    ids = [h.norm.id for h in retriever.search(item["q"], k=3)]
    top1 += ids[:1] == [item["expect"]]
    top3 += item["expect"] in ids
    mark = "✓" if item["expect"] in ids else "✗"
    print(f"{mark} {item['q']:<60} ожидали {item['expect']:<20} нашли {ids}")
n = len(questions)
print(f"\nВопросов: {n}. Точность топ-1: {top1}/{n} = {top1 / n:.0%}. Топ-3: {top3}/{n} = {top3 / n:.0%}.")
