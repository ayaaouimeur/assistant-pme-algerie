"""Transparence : d'où viennent les réponses, ce que mesurent les tests, ce que l'outil ne sait pas faire."""
from __future__ import annotations

import json

import streamlit as st

from pme.corpus import ROOT, consulted_on, load_passages, load_sites, load_sources
from pme.outils import activites
from vues.commun import REPO, plain

passages, sources = load_passages(), load_sources()
official = sum(s.officiel for s in sources.values())
count = f"{len(activites()):,}".replace(",", "\u202f")

st.title("Sources et limites")
st.markdown(
    f"L'assistant répond à partir de {len(passages)} passages rédigés pour ce projet d'après {len(sources)} pages, "
    f"dont {official} officielles, lues le {consulted_on():%d/%m/%Y}. Il s'appuie aussi sur {len(load_sites())} adresses "
    f"officielles et sur la liste des {count} activités d'auto-entrepreneur."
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
    "1. L'assistant relit votre conversation, puis cherche les passages les plus proches de votre message, par les mots et par le sens.\n"
    "2. Pour un montant, il utilise un calculateur du projet. Il ne calcule jamais lui-même.\n"
    "3. Un programme contrôle chaque phrase avant de l'afficher. Un nombre absent des preuves ou une adresse absente de l'annuaire "
    "officiel fait retirer la phrase.\n"
    "4. S'il ne trouve pas l'information, l'assistant le dit et indique l'organisme à contacter."
)

st.header("Limites")
st.markdown(
    "- Les règles changent. La loi de finances 2027 a été signée le 20 décembre 2026 et n'est pas encore intégrée.\n"
    "- Le contrôle porte sur les nombres et les liens. Il ne voit pas un vrai nombre attribué à la mauvaise situation, ni une phrase sans nombre mal comprise : lisez la source avant de décider.\n"
    "- Certaines pages officielles se contredisent. L'assistant le signale quand il le sait.\n"
    "- Les cas particuliers demandent l'avis d'un notaire, d'un comptable ou de l'administration."
)

st.header("Sites officiels")
st.markdown("Les seules adresses que l'assistant a le droit de donner.\n\n" + "\n".join(f"- [{plain(s.nom)}]({s.url}) : {plain(s.usage)}" for s in load_sites()))

st.header("Toutes les sources")
groups: dict[str, list] = {}
for source in sorted(sources.values(), key=lambda s: (not s.officiel, s.organisme, s.titre)):
    groups.setdefault(source.organisme + ("" if source.officiel else " (source non officielle)"), []).append(source)
for name, items in groups.items():
    lines = [f"- [{plain(s.titre)}]({s.url})" + (f", page du {s.page:%d/%m/%Y}" if s.page else "") for s in items]
    st.markdown(f"**{plain(name)}**\n\n" + "\n".join(lines))
st.markdown(f"Une erreur ou une règle qui a changé ? [Signalez-la sur GitHub]({REPO}/issues).")
