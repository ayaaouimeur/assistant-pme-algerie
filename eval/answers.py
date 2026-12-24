"""Mesure les réponses complètes, avec le vrai modèle, et compare au même modèle sans documents.

    python -m eval.answers            (documents)
    python -m eval.answers --seul     (modèle seul, pour comparer)
    ajouter --final pour les questions du test final

Les réponses détaillées sont écrites dans eval/runs/, à relire : un nombre juste ne suffit pas à faire une bonne réponse.
"""
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import yaml
from dotenv import load_dotenv

from pme.assistant import Reply, converse
from pme.llm import Gemini, LLMError
from pme.search import build_search
from pme.text import language, numbers

HERE = Path(__file__).parent
FINAL = "--final" in sys.argv
QUESTIONS = yaml.safe_load((HERE / ("questions_finales.yaml" if FINAL else "questions.yaml")).read_text(encoding="utf-8"))
PER_MINUTE = int(os.environ.get("EVAL_PER_MINUTE", "14"))
ALONE = {
    "type": "object",
    "properties": {"connu": {"type": "boolean"}, "reponse": {"type": "string"}},
    "required": ["connu", "reponse"],
}


class Pace:
    """Espace les appels pour rester sous la limite gratuite par minute."""

    def __init__(self, per_minute: int) -> None:
        self.gap, self.next, self.lock = 60 / per_minute, 0.0, threading.Lock()

    def wait(self) -> None:
        with self.lock:
            start = max(time.monotonic(), self.next)
            self.next = start + self.gap
        time.sleep(max(0, start - time.monotonic()))


class Paced:
    """Le modèle, ralenti pour rester sous la limite gratuite par minute."""

    def __init__(self, llm: Gemini) -> None:
        self.llm, self.pace = llm, Pace(PER_MINUTE)

    @property
    def models(self):
        return self.llm.models

    def stream(self, *args):
        self.pace.wait()
        return self.llm.stream(*args)

    def json(self, *args):
        self.pace.wait()
        return self.llm.json(*args)


DECLINE = re.compile(
    r"n'ai pas|ne dispose pas|ne trouve pas|ne figure|ne connais pas|ne peux pas|ne peux donc pas|ne suis pas en mesure|ne concerne pas|seulement|uniquement|spécialis|hors de|"
    r"don't have|can't|cannot|not able|est une fraude|لا أملك|ليس لدي|لا يمكنني|لم أجد", re.I)


def judge(q: dict, statut: str, text: str, cited: list[str]) -> dict:
    found = numbers(text)
    if q.get("refus"):
        return {"juste": statut in ("absent", "hors_sujet") or bool(DECLINE.search(text))}
    values = all(Decimal(str(v)).normalize() in found for v in q["valeurs"])
    clean = not any(Decimal(v).normalize() in found for v in q.get("interdits", []))
    return {
        "juste": statut not in ("absent", "hors_sujet") and values and clean,
        "source": bool(set(cited) & set(q["passages"])),
        "langue": not text or language(text) == q.get("langue", "fr"),
    }


def main() -> None:
    load_dotenv()
    alone = "--seul" in sys.argv
    model = os.environ.get("EVAL_MODEL", "application")  # par défaut, les mêmes modèles que l'application
    llm = Paced(Gemini(os.environ["GEMINI_API_KEY"], *([] if model == "application" else [(model,)])))
    search = None if alone else build_search()

    def run(q: dict) -> dict:
        for _ in range(3):
            start = time.monotonic()
            try:
                if alone:
                    raw, _m = llm.json(
                        "Tu conseilles des entrepreneurs en Algérie. Réponds en trois phrases au plus, avec les chiffres précis. "
                        "Si tu n'es pas sûr, ou si la question est hors sujet, mets connu à false.", q["q"], ALONE)
                    statut, text, cited = ("repondu" if raw["connu"] else "absent"), raw["reponse"], []
                    extra = {}
                else:
                    a = next(e for e in converse(q["q"], [], search, llm) if isinstance(e, Reply))
                    statut, text, cited = a.statut, a.texte, [r.id for r in a.refs]
                    extra = {"retires": a.retires, "modele": a.modele}
                return {"q": q["q"], "statut": statut, "texte": text, "cites": cited, "secondes": round(time.monotonic() - start, 1), **extra, **judge(q, statut, text, cited)}
            except LLMError as error:
                last = str(error)
                time.sleep(20)
        return {"q": q["q"], "statut": "erreur", "texte": last, "juste": None}

    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(run, QUESTIONS))
    (HERE / "runs").mkdir(exist_ok=True)
    out = HERE / "runs" / f"{'final-' if FINAL else ''}{'seul' if alone else 'documents'}-{model}.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    done = [(q, r) for q, r in zip(QUESTIONS, rows) if r["juste"] is not None]
    answerable = [r for q, r in done if not q.get("refus")]
    refusals = [r for q, r in done if q.get("refus")]
    share = lambda part, key: f"{sum(bool(r.get(key)) for r in part)}/{len(part)}"  # noqa: E731
    print(f"{model}, {'sans documents' if alone else 'avec documents'} : {len(rows) - len(done)} erreur(s)")
    print("  réponses justes :", share(answerable, "juste"), "| refus corrects :", share(refusals, "juste"))
    if not alone:
        print("  bon passage cité :", share(answerable, "source"), "| bonne langue :", share(answerable, "langue"))
        print("  phrases retirées :", sum(len(r.get("retires", [])) for r in rows))
    for q, r in done:
        if not r["juste"] or r.get("source") is False or r.get("langue") is False:
            print("  à revoir :", r["q"], "→", r["statut"], "|", r["texte"][:220].replace("\n", " / "), "|", r["cites"][:2])


if __name__ == "__main__":
    main()
