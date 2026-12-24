"""Mesure la recherche seule, sans LLM : le bon passage est-il trouvé ?

    python -m eval.retrieval
"""
from pathlib import Path

import yaml

from pme.corpus import load_passages
from pme.embed import Embedder
from pme.search import Search

QUESTIONS = yaml.safe_load((Path(__file__).parent / "questions.yaml").read_text(encoding="utf-8"))
K = 7  # comme dans la conversation


def rank(hits, expected) -> int | None:
    return next((i for i, hit in enumerate(hits, 1) if hit.passage.id in expected), None)


def measure(search, questions) -> dict:
    ranks = [rank(search(q["q"], K), q["passages"]) for q in questions]
    n = len(ranks)
    return {
        "n": n,
        "premier": sum(r == 1 for r in ranks) / n,
        "trouve": sum(r is not None for r in ranks) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
        "manques": [q["q"] for q, r in zip(questions, ranks) if r is None],
    }


class MeaningOnly(Search):
    def by_keywords(self, query):
        return super().by_keywords(query) * 0


def main() -> None:
    known = {p.id for p in load_passages()}
    asked = [q for q in QUESTIONS if not q.get("refus")]
    unknown = {p for q in asked for p in q["passages"]} - known
    assert not unknown, f"Passages inconnus dans questions.yaml : {unknown}"
    embedder = Embedder()
    systems = {"mots-clés": Search(), "sens": MeaningOnly(embedder), "hybride": Search(embedder)}
    for label, part in (("réglage", [q for q in asked if not q.get("tenue")]), ("tenues", [q for q in asked if q.get("tenue")])):
        for name, search in systems.items():
            m = measure(search, part)
            print(f"{label:8} {name:10} n={m['n']:2}  1er rang {m['premier']:.0%}  dans les {K} {m['trouve']:.0%}  MRR {m['mrr']:.2f}")
            if name == "hybride":
                print("   manqués :", m["manques"] or "aucun")


if __name__ == "__main__":
    main()
