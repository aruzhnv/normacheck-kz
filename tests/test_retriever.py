import json
from pathlib import Path

from normacheck.assistant import answer_question, cited_ids
from normacheck.kb import KnowledgeBase
from normacheck.llm import LLM, LLMConfig
from normacheck.retriever import NormRetriever

QUESTIONS = json.loads((Path(__file__).parent / "eval_questions.json").read_text(encoding="utf-8"))


def test_knowledge_base_is_consistent():
    kb = KnowledgeBase()
    assert len(kb) >= 40
    for n in kb.norms:
        assert n.text and n.clause and n.status in {"verified", "to_verify"}


def test_retrieval_quality_hit_at_3():
    r = NormRetriever(KnowledgeBase())
    hits = sum(1 for item in QUESTIONS if item["expect"] in [h.norm.id for h in r.search(item["q"], k=3)])
    assert hits / len(QUESTIONS) >= 0.8, f"hit@3 = {hits}/{len(QUESTIONS)}"


def test_offline_answer_returns_sources():
    r = NormRetriever(KnowledgeBase())
    ans = answer_question("Какой уклон пандуса допускается?", r, LLM(LLMConfig()))
    assert ans.mode == "offline" and ans.sources[0].id == "MGN-4.3.2.30"


def test_cited_ids():
    assert cited_ids("Уклон не более 5 % [MGN-4.3.2.30], ширина 1,2 м [MGN-4.3.2.22].") == ["MGN-4.3.2.30", "MGN-4.3.2.22"]


def test_parse_json_repairs_truncated_answer():
    from normacheck.llm import parse_json
    cut = '```json\n{"floors": 9, "has_lift": true, "rooms": [{"type": "кухня", "area_m2": 7.4}, {"type": "спаль'
    d = parse_json(cut)
    assert d["floors"] == 9 and d["has_lift"] is True and d["rooms"] == [{"type": "кухня", "area_m2": 7.4}]
    assert parse_json('{"a": "x, y", "b": 2}') == {"a": "x, y", "b": 2}
