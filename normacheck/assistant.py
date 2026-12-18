"""Сценарии работы ИИ: ответ на вопрос по нормам, заключение по проверке, список уточнений."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import i18n, prompts
from .kb import Norm
from .llm import LLM, LLMError
from .retriever import NormRetriever
from .rules import Finding, ProjectParams, OK


@dataclass
class Answer:
    text: str
    sources: list[Norm] = field(default_factory=list)
    mode: str = "llm"  # llm | offline | error
    note: str = ""


def format_context(norms: list[Norm]) -> str:
    lines = []
    for n in norms:
        status = "сверено с официальным текстом" if n.verified else "требует сверки с актуальной редакцией"
        lines.append(f"[{n.id}] {n.ref} ({status}): {n.text}")
    return "\n".join(lines)


def cited_ids(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\[([A-Z]+-[A-Z0-9.\-]+)\]", text)))


def _offline_answer(hits_norms: list[Norm], note: str = "") -> Answer:
    if not hits_norms:
        return Answer("В базе знаний нет нормы по этому вопросу. Попробуйте переформулировать или "
                      "обратитесь к полному тексту документа на egfntd.kz.", [], "offline", note)
    top = hits_norms[:3]
    body = "\n\n".join(f"**{n.ref}** [{n.id}]\n\n{n.text}" for n in top)
    return Answer("Найденные пункты норм (без генерации текста моделью):\n\n" + body, top, "offline", note)


def answer_question(question: str, retriever: NormRetriever, llm: LLM, k: int = 6, lang: str = "ru") -> Answer:
    hits = retriever.search(question, k=k)
    norms = [h.norm for h in hits]
    if not norms:
        return _offline_answer([])
    if not llm.available:
        return _offline_answer(norms, "Модель не подключена: показаны найденные пункты.")
    try:
        text = llm.chat(prompts.QA_SYSTEM + i18n.AI_LANG.get(lang, ""),
                        prompts.QA_USER.format(context=format_context(norms), question=question))
    except LLMError as e:
        return _offline_answer(norms, f"{e}. Показаны найденные пункты.")
    used = cited_ids(text)
    known = {n.id for n in norms}
    unknown = [i for i in used if i not in known]
    sources = [n for n in norms if n.id in used] or norms[:3]
    note = ""
    if unknown:
        # защита от выдуманных ссылок: модель сослалась на id, которого не было в контексте
        note = "Внимание: в ответе есть ссылки, которых нет в базе знаний (" + ", ".join(unknown) + "). Проверьте ответ вручную."
    return Answer(text, sources, "llm", note)


def findings_to_text(findings: list[Finding]) -> str:
    return "\n".join(
        f"- [{f.status_ru}] {f.title}: факт {f.actual}; норма {f.required}; нормы: {', '.join(f.norm_ids)}. {f.message}"
        for f in findings
    )


def explain_findings(params: ProjectParams, findings: list[Finding], retriever: NormRetriever, llm: LLM,
                     lang: str = "ru") -> Answer:
    problems = [f for f in findings if f.status != OK]
    ids = list(dict.fromkeys(i for f in problems for i in f.norm_ids))
    norms = retriever.by_ids(ids)
    if not problems:
        return Answer("По введённым параметрам нарушений не найдено. Это не заменяет экспертизу: "
                      "проверены только те показатели, которые вы указали.", norms, "offline")
    if llm.available:
        try:
            text = llm.chat(prompts.EXPLAIN_SYSTEM + i18n.AI_LANG.get(lang, ""), prompts.EXPLAIN_USER.format(
                name=params.name, building_type=params.building_type,
                findings=findings_to_text(problems), context=format_context(norms)))
            return Answer(text, norms, "llm")
        except LLMError as e:
            note = f"{e}. Заключение собрано по шаблону."
    else:
        note = "Модель не подключена: заключение собрано по шаблону."
    lines = ["**Что исправить:**"]
    for i, f in enumerate(problems, 1):
        refs = "; ".join(n.ref for n in retriever.by_ids(f.norm_ids))
        lines.append(f"{i}. {f.message} {f.advice} ({refs})")
    return Answer("\n".join(lines), norms, "offline", note)


def suggest_missing_checks(description: str, retriever: NormRetriever, llm: LLM, lang: str = "ru") -> Answer:
    """Третья ИИ-функция: по описанию проекта подсказывает, какие нормы ещё стоит проверить."""
    hits = retriever.search(description[:2000], k=10, min_score=0.02)
    norms = [h.norm for h in hits]
    if not llm.available or not norms:
        return _offline_answer(norms, "Модель не подключена: показаны нормы, близкие к описанию.")
    try:
        text = llm.chat(prompts.REVIEW_SYSTEM + i18n.AI_LANG.get(lang, ""),
                        f"Описание проекта:\n{description[:6000]}\n\n<нормы>\n{format_context(norms)}\n</нормы>",
                        max_tokens=800)
    except LLMError as e:
        return _offline_answer(norms, str(e))
    used = cited_ids(text)
    return Answer(text, [n for n in norms if n.id in used] or norms[:3], "llm")
