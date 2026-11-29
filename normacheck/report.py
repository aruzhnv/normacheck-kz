"""Формирование отчёта с замечаниями (DOCX и Markdown)."""
from __future__ import annotations

import io
import re
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from .kb import KnowledgeBase
from .rules import OK, VIOLATION, Finding, ProjectParams, summarize

DISCLAIMER = ("Отчёт сформирован автоматически сервисом NormaCheck KZ и носит справочный характер. "
              "Он не заменяет государственную или комплексную вневедомственную экспертизу. "
              "Пункты со статусом «требует сверки» необходимо проверить по актуальной редакции документа.")
COLORS = {OK: "E2F0D9", VIOLATION: "F8D7DA", "warning": "FFF2CC"}


def _shade(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _norm_refs(kb: KnowledgeBase, ids: list[str]) -> str:
    out = []
    for i in ids:
        n = kb.get(i)
        if n:
            out.append(n.ref + ("" if n.verified else " (требует сверки)"))
    return "; ".join(out)


def build_docx(params: ProjectParams, findings: list[Finding], conclusion: str, kb: KnowledgeBase) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")

    h = doc.add_heading("Отчёт о проверке проекта на соответствие нормам РК", level=1)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    s = summarize(findings)
    doc.add_paragraph(f"Объект: {params.name}")
    doc.add_paragraph(f"Тип здания: {params.building_type}" + (f", этажей: {params.floors}" if params.floors else ""))
    doc.add_paragraph(f"Дата проверки: {date.today():%d.%m.%Y}")
    p = doc.add_paragraph()
    run = p.add_run(f"Проверено показателей: {s['total']}. Нарушений: {s['violation']}. "
                    f"Требуют уточнения: {s['warning']}. Соответствует: {s['ok']}.")
    run.bold = True

    doc.add_heading("1. Результаты проверки", level=2)
    table = doc.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ["№", "Показатель", "Факт", "Норма", "Статус", "Основание"]):
        cell.text = text
        cell.paragraphs[0].runs[0].bold = True
        _shade(cell, "D9D9D9")
    order = {VIOLATION: 0, "warning": 1, OK: 2}
    for i, f in enumerate(sorted(findings, key=lambda x: order[x.status]), 1):
        row = table.add_row().cells
        for cell, text in zip(row, [str(i), f.title, f.actual, f.required, f.status_ru, _norm_refs(kb, f.norm_ids)]):
            cell.text = text
            for par in cell.paragraphs:
                for r in par.runs:
                    r.font.size = Pt(9)
        _shade(row[4], COLORS[f.status])

    problems = [f for f in findings if f.status != OK]
    if problems:
        doc.add_heading("2. Замечания и рекомендации", level=2)
        for i, f in enumerate(problems, 1):
            par = doc.add_paragraph(style="List Number")
            # сообщение обычно уже начинается с названия показателя — не повторяем его дважды
            if f.message.startswith(f.title):
                par.add_run(f.title).bold = True
                par.add_run(f"{f.message[len(f.title):]} {f.advice}".rstrip())
            else:
                par.add_run(f"{f.title}. ").bold = True
                par.add_run(f"{f.message} {f.advice}".strip())
            ref = doc.add_paragraph(f"Основание: {_norm_refs(kb, f.norm_ids)}")
            ref.runs[0].italic = True
            ref.runs[0].font.size = Pt(9)

    # шаблонное заключение (без модели) повторяет раздел 2 — в отчёт идёт только текст модели
    if conclusion and not conclusion.startswith("**Что исправить:**"):
        doc.add_heading("3. Заключение ИИ-ассистента", level=2)
        for line in conclusion.splitlines():
            line = re.sub(r"\*\*(.+?)\*\*", r"\1", line).strip()
            line = re.sub(r"^#+\s*", "", line)
            if line:
                doc.add_paragraph(line)

    doc.add_heading("Тексты применённых норм", level=2)
    for nid in dict.fromkeys(i for f in findings for i in f.norm_ids):
        n = kb.get(nid)
        if n:
            par = doc.add_paragraph()
            par.add_run(f"{n.ref}. ").bold = True
            par.add_run(n.text)

    note = doc.add_paragraph(DISCLAIMER)
    note.runs[0].italic = True
    note.runs[0].font.size = Pt(9)
    note.runs[0].font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_markdown(params: ProjectParams, findings: list[Finding], conclusion: str, kb: KnowledgeBase) -> str:
    s = summarize(findings)
    lines = [f"# Отчёт о проверке: {params.name}", "",
             f"Дата: {date.today():%d.%m.%Y}. Нарушений: {s['violation']}, уточнить: {s['warning']}, "
             f"соответствует: {s['ok']}.", "",
             "| Показатель | Факт | Норма | Статус | Основание |", "|---|---|---|---|---|"]
    for f in findings:
        lines.append(f"| {f.title} | {f.actual} | {f.required} | {f.status_ru} | {_norm_refs(kb, f.norm_ids)} |")
    if conclusion:
        lines += ["", "## Заключение", "", conclusion]
    lines += ["", f"_{DISCLAIMER}_"]
    return "\n".join(lines)
