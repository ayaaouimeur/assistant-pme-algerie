"""Éléments partagés par les pages."""
from __future__ import annotations

import os
import re

import streamlit as st

from pme.corpus import Passage, consulted_on, load_passages
from pme.search import Search, build_search

REPO = "https://github.com/ayaaouimeur/aide-decision-pme"
CSS = """
<style>
.block-container {max-width: 46rem; padding-top: 5.5rem; padding-bottom: 3rem;}
h1 {letter-spacing: -0.02em; text-wrap: balance;}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {line-height: 1.65;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: var(--st-text-color); opacity: 1;}
[data-testid="stCaptionContainer"] {opacity: .74;}
[class*="st-key-arabe"] [data-testid="stMarkdownContainer"] {direction: rtl; text-align: right;}
[class*="st-key-question"] {border-inline-start: 3px solid var(--st-primary-color, #0b6a58); padding-inline-start: 1rem;}
[class*="st-key-question"] p {font-weight: 620; font-size: 1.1rem;}
</style>
"""


def style() -> None:
    st.html(CSS)


def footer() -> None:
    st.divider()
    st.caption(
        "Information générale, qui ne remplace pas un conseil juridique ou fiscal. Vérifiez auprès de l'administration "
        f"avant de décider. Documents vérifiés le {consulted_on():%d/%m/%Y}.  \n"
        f"Conçu par Aya Aouimeur. [Code et tests sur GitHub]({REPO})"
    )


def secret(name: str) -> str:
    """Clé lue dans l'environnement (.env) ou dans les secrets de Streamlit Cloud."""
    if value := os.environ.get(name):
        return value
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        return ""


@st.cache_resource(show_spinner="Préparation de la recherche…")
def search_engine() -> Search:
    return build_search()


@st.cache_data
def passage_index() -> dict[str, Passage]:
    return {p.id: p for p in load_passages()}


def plain(text: str) -> str:
    """Neutralise la mise en forme : le texte du modèle s'affiche tel quel, sans lien ni image."""
    return re.sub(r"([\\`*_{}\[\]<>#$~|!:])", r"\\\1", text)


def source_links(passage: Passage) -> str:
    parts = []
    for s in passage.sources:
        when = f", page du {s.page:%d/%m/%Y}" if s.page else ""
        kind = "" if s.officiel else " (source non officielle)"
        parts.append(f"- [{plain(s.organisme)} : {plain(s.titre)}]({s.url}){when}{kind}")
    return "\n".join(parts)


def proof(*ids: str) -> None:
    """Affiche les règles utilisées par un simulateur, avec leurs sources."""
    index = passage_index()
    with st.expander("Règles utilisées et sources"):
        for i in ids:
            st.markdown(f"**{index[i].titre}**  \n{plain(index[i].texte)}\n\n{source_links(index[i])}")
