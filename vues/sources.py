"""Transparence : d'où viennent les réponses, ce que mesurent les tests, ce que l'outil ne sait pas faire."""
from __future__ import annotations

import json

import streamlit as st

from pme.corpus import ROOT, consulted_on, load_passages, load_sources
from vues.commun import REPO, plain

passages, sources = load_passages(), load_sources()
official = sum(s.officiel for s in sources.values())

st.title("Sources et limites")
st.markdown(
    f"L'assistant répond à partir de {len(passages)} passages rédigés pour ce projet d'après {len(sources)} pages, "
    f"dont {official} officielles, lues le {consulted_on():%d/%m/%Y}."
)

results = ROOT / "eval" / "results.json"
if results.exists():
    r = json.loads(results.read_text(encoding="utf-8"))
    st.header("Résultats des tests")
    st.markdown(r["resume"])
    with st.container(horizontal=True):
        for label, value in r["chiffres"].items():
            st.metric(label, value)
    st.caption(r["note"])

st.header("Comment une réponse est vérifiée")
st.markdown(
    "1. La recherche trouve les passages les plus proches de la question, par les mots et par le sens.\n"
    "2. Le modèle rédige une réponse et doit citer un passage pour chaque phrase.\n"
    "3. Un programme contrôle ensuite chaque phrase. Si la citation n'existe pas, ou si un nombre ne figure pas dans "
    "les passages cités, la phrase est retirée."
)

st.header("Limites")
st.markdown(
    "- Les règles changent. La loi de finances 2027 a été signée le 20 décembre 2026 et n'est pas encore intégrée.\n"
    "- Le contrôle porte sur les citations et les nombres. Il ne voit pas un vrai nombre attribué à la mauvaise situation : lisez le passage cité avant de décider.\n"
    "- Certaines pages officielles se contredisent. L'assistant le signale quand il le sait.\n"
    "- Les cas particuliers demandent l'avis d'un notaire, d'un comptable ou de l'administration."
)

st.header("Toutes les sources")
groups: dict[str, list] = {}
for source in sorted(sources.values(), key=lambda s: (not s.officiel, s.organisme, s.titre)):
    groups.setdefault(source.organisme + ("" if source.officiel else " (source non officielle)"), []).append(source)
for name, items in groups.items():
    lines = [f"- [{plain(s.titre)}]({s.url})" + (f", page du {s.page:%d/%m/%Y}" if s.page else "") for s in items]
    st.markdown(f"**{plain(name)}**\n\n" + "\n".join(lines))
st.markdown(f"Une erreur ou une règle qui a changé ? [Signalez-la sur GitHub]({REPO}/issues).")
