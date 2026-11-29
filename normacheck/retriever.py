"""Поиск релевантных пунктов норм (retrieval-часть RAG).

Используется TF-IDF по символьным n-граммам: он устойчив к русским окончаниям
(«пандус», «пандуса», «пандусов») и не требует платного API эмбеддингов.
"""
from __future__ import annotations

from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .kb import KnowledgeBase, Norm


@dataclass
class Hit:
    norm: Norm
    score: float


class NormRetriever:
    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        corpus = [n.search_text().lower() for n in kb.norms]
        self.char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.word_vec = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True,
                                        token_pattern=r"(?u)\b[\w,.:]+\b")
        self.char_m = self.char_vec.fit_transform(corpus)
        self.word_m = self.word_vec.fit_transform(corpus)

    def search(self, query: str, k: int = 5, min_score: float = 0.05) -> list[Hit]:
        q = query.lower().strip()
        if not q:
            return []
        s_char = cosine_similarity(self.char_vec.transform([q]), self.char_m)[0]
        s_word = cosine_similarity(self.word_vec.transform([q]), self.word_m)[0]
        scores = 0.7 * s_char + 0.3 * s_word
        order = scores.argsort()[::-1][:k]
        return [Hit(self.kb.norms[i], float(scores[i])) for i in order if scores[i] >= min_score]

    def by_ids(self, ids: list[str]) -> list[Norm]:
        return [n for n in (self.kb.get(i) for i in ids) if n is not None]
