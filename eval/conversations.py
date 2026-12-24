"""Mesure de vraies conversations, avec le vrai modèle.

    python -m eval.conversations            (réglage)
    python -m eval.conversations --final    (test final, à lancer une seule fois)

Les échanges complets sont écrits dans eval/runs/, à relire : un nombre juste ne suffit pas à faire une bonne réponse.
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import yaml
from dotenv import load_dotenv

from eval.answers import DECLINE, Paced
from pme.assistant import Line, Reply, Step, converse
from pme.llm import Gemini, LLMError
from pme.search import build_search
from pme.text import language, numbers

HERE = Path(__file__).parent
def judge(q: dict, r: Reply) -> dict:
    found, flat = numbers(r.texte), r.texte.lower().replace("\u202f", " ").replace("\u00a0", " ")
    has = lambda v: Decimal(str(v)).normalize() in found  # noqa: E731
    checks = {
        "valeurs": all(map(has, q["valeurs"])) if "valeurs" in q else None,
        "un_de": any(map(has, q["un_de"])) if "un_de" in q else None,
        "liens": any(f"]({u})" in r.texte for u in q["liens"]) if "liens" in q else None,
        "mots": any(str(m).lower() in flat for m in q["mots"]) if "mots" in q else None,
        "refus": (r.statut in ("absent", "hors_sujet") or bool(DECLINE.search(r.texte))) if q.get("refus") else None,
        "langue": language(re.sub(r"\([^)]*\)", "", r.texte)) == q["langue"] if "langue" in q else None,
    }
    return {k: v for k, v in checks.items() if v is not None}


def main() -> None:
    load_dotenv()
    final = "--final" in sys.argv
    talks = yaml.safe_load((HERE / ("conversations_finales.yaml" if final else "conversations.yaml")).read_text(encoding="utf-8"))
    chosen = os.environ.get("EVAL_MODEL")  # par défaut, les mêmes modèles que l'application
    llm, search = Paced(Gemini(os.environ["GEMINI_API_KEY"], *([(chosen,)] if chosen else []))), build_search()

    def talk(messages: list[dict]) -> list[dict]:
        history, rows = [], []
        for q in messages:
            reply, error = None, ""
            for _ in range(4):
                steps, start, first = [], time.monotonic(), None
                try:
                    for event in converse(q["q"], history, search, llm):
                        if isinstance(event, Step):
                            steps.append(event.text)
                        elif isinstance(event, Line):
                            first = first or time.monotonic() - start
                        else:
                            reply = event
                    break
                except LLMError as e:
                    error = str(e)
                    time.sleep(15)
            if reply is None:
                rows.append({"q": q["q"], "erreur": error, "juste": None})
                continue
            history.append(reply)
            checks = judge(q, reply)
            rows.append({
                "q": q["q"], "statut": reply.statut, "modele": reply.modele, "texte": reply.texte, "etapes": steps, "sources": [r.titre for r in reply.refs], "suite": reply.suite,
                "retires": reply.retires, "secondes": round(first or 0, 1), "controles": checks, "juste": all(checks.values()),
            })
        return rows

    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(talk, talks))
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / f"conversations{'-finales' if final else ''}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = [r for t in results for r in t]
    done = [r for r in rows if r["juste"] is not None]
    print(f"{chosen or 'application'} : {sum(r['juste'] for r in done)}/{len(done)} réponses justes, {len(rows) - len(done)} erreur(s)")
    print(f"conversations entièrement justes : {sum(all(r['juste'] for r in t) for t in results)}/{len(results)} | phrases retirées : {sum(len(r['retires']) for r in done)}")
    for r in done:
        if not r["juste"] or r["retires"]:
            print("  -", r["q"], "|", {k: v for k, v in r["controles"].items() if not v}, "|", r["texte"][:260].replace("\n", " / "), "| retiré :", r["retires"])


if __name__ == "__main__":
    main()
