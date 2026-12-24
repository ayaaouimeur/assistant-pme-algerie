"""Recherche hybride : mots-clés (BM25) et sens (embeddings), fusionnés par rang."""
from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .corpus import Passage, load_passages
from .text import keywords

log = logging.getLogger(__name__)
K1, B = 1.4, 0.6  # réglages classiques de BM25, pour des passages courts
RRF = 20  # plus la valeur est petite, plus les premiers rangs comptent


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float


class Search:
    def __init__(self, embedder=None, passages: tuple[Passage, ...] | None = None) -> None:
        self.passages = passages or load_passages()
        # Le titre compte double : il dit de quoi parle le passage.
        docs = [Counter(keywords(f"{p.titre} {p.titre} {p.contenu}")) for p in self.passages]
        self.docs, self.lengths = docs, [sum(d.values()) for d in docs]
        self.mean_length = sum(self.lengths) / len(docs)
        seen = Counter(word for d in docs for word in d)
        self.idf = {w: math.log(1 + (len(docs) - n + 0.5) / (n + 0.5)) for w, n in seen.items()}
        self.embedder = embedder
        self.vectors = embedder([p.contenu for p in self.passages], "passage") if embedder else None

    def by_keywords(self, query: str) -> np.ndarray:
        scores = np.zeros(len(self.docs))
        for word in set(keywords(query, expand=True)):
            if word not in self.idf:
                continue
            for i, doc in enumerate(self.docs):
                if tf := doc.get(word):
                    norm = K1 * (1 - B + B * self.lengths[i] / self.mean_length)
                    scores[i] += self.idf[word] * tf * (K1 + 1) / (tf + norm)
        return scores

    def by_meaning(self, query: str) -> np.ndarray:
        return self.vectors @ self.embedder([query], "query")[0]

    def __call__(self, query: str, k: int = 6, previous: str = "") -> list[Hit]:
        """previous : la question d'avant, pour comprendre une relance comme « et pour une SARL ? »."""
        rankings = []
        for text, weight in ((query, 1.0), (f"{previous} {query}", 0.6)) if previous else ((query, 1.0),):
            rankings.append((self.by_keywords(text), weight))
            if self.vectors is not None:
                rankings.append((self.by_meaning(text), weight))
        fused = np.zeros(len(self.passages))
        for scores, weight in rankings:
            for rank, i in enumerate(np.argsort(-scores, kind="stable")):
                if scores[i] > 0:
                    fused[i] += weight / (RRF + rank)
        best = [i for i in np.argsort(-fused, kind="stable")[:k] if fused[i] > 0]
        return [Hit(self.passages[i], float(fused[i])) for i in best]


def build_search() -> Search:
    """Sans modèle de sens (pas de réseau, mémoire insuffisante), la recherche par mots-clés suffit pour démarrer."""
    try:
        from .embed import Embedder

        return Search(Embedder())
    except Exception as error:  # noqa: BLE001
        log.warning("Recherche par le sens indisponible (%s) : mots-clés seulement.", error)
        return Search()
