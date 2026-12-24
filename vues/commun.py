"""Éléments partagés par les pages."""
from __future__ import annotations

import os
import re
from concurrent.futures import Future, ThreadPoolExecutor

import streamlit as st

from pme.corpus import Passage, Source, consulted_on, load_passages
from pme.search import Search, build_search

CSS = """
<style>
/* Mêmes couleurs que .streamlit/config.toml : clair, puis sombre */
.stApp {
  --accent: light-dark(#0b6a58, #4fc3a6); --lien: light-dark(#0b6a58, #6fd3b9); --bulle: light-dark(#e4efeb, #20332e);
  --bord: light-dark(#cfdcd8, #2c403b); --fond: light-dark(#ffffff, #0f1917); --doux: light-dark(#eef4f2, #182623);
}
.block-container {max-width: 47rem; padding-top: 4.5rem; padding-bottom: 2.5rem;}
h1 {letter-spacing: -0.025em; text-wrap: balance;}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {line-height: 1.65;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: inherit; opacity: 1;}
[data-testid="stCaptionContainer"] {opacity: .74;}
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * {font-size: 1.02rem; font-weight: 680; letter-spacing: -0.01em; color: inherit; opacity: 1;}

/* Les boutons « Fork » et GitHub ajoutés par Streamlit Cloud n'ont pas d'intérêt pour les visiteurs. Le menu du thème reste. */
[data-testid="stToolbarActions"] {display: none;}

/* Signature discrète */
.signature {font-size: .78rem; opacity: .65; margin: 0;}

/* Conversation */
[class*="st-key-question-"] {align-items: flex-end; margin-top: .9rem;}
[class*="st-key-question-"] [data-testid="stMarkdownContainer"] {
  background: var(--bulle); border-radius: 1.1rem 1.1rem .3rem 1.1rem; padding: .6rem 1.05rem; max-width: min(34rem, 84vw); overflow-wrap: anywhere;
}
[class*="st-key-question-"] p {margin: 0;}
[class*="st-key-reponse-"] {gap: .7rem; margin-top: .35rem;}
[class*="st-key-reponse-"] [data-testid="stMarkdownContainer"] li {margin-bottom: .3rem;}
[class*="-ar-"] [data-testid="stMarkdownContainer"] {direction: rtl; text-align: right;}
[class*="-ar-"] summary {direction: rtl;}

/* Numéros de source : de petites pastilles cliquables */
a[title^="Source "] {
  display: inline-block; min-width: 1.5em; padding: 0 .38em; margin-inline: .12em; border-radius: .3rem; text-align: center;
  font-size: .72em; font-weight: 650; line-height: 1.6; vertical-align: .12em; text-decoration: none !important;
  background: var(--bulle); color: var(--lien) !important; transition: background .15s, color .15s;
}
a[title^="Source "]:hover, a[title^="Source "]:focus-visible {background: var(--accent); color: var(--fond) !important;}

/* Ce que l'assistant est en train de faire */
.etape {display: flex; align-items: center; gap: .6rem; opacity: .8; min-height: 1.65rem;}
.etape::before {content: ""; flex: none; width: .55rem; height: .55rem; border-radius: 50%; background: var(--accent); animation: pouls 1.1s ease-in-out infinite;}
[class*="-ar-"] .etape {direction: rtl;}
@keyframes pouls {50% {opacity: .25; transform: scale(.7);}}
@media (prefers-reduced-motion: reduce) {.etape::before {animation: none;}}

/* Questions proposées */
[class*="st-key-suite-"] button, .st-key-exemples button {height: auto; font-weight: 450; border: 1px solid var(--bord); background: var(--fond);}
[class*="st-key-suite-"] button:hover, .st-key-exemples button:hover {border-color: var(--accent); background: var(--doux);}
[class*="st-key-suite-"] button [data-testid="stMarkdownContainer"], .st-key-exemples button [data-testid="stMarkdownContainer"],
[class*="st-key-suite-"] button p, .st-key-exemples button p {white-space: normal; overflow: visible; text-align: start; line-height: 1.45;}
[class*="st-key-suite-"] button {border-radius: 1.2rem; padding: .35rem .95rem; min-height: 2.2rem;}
[class*="st-key-suite-"] button p {font-size: .93rem;}
[class*="st-key-suite-ar-"] {direction: rtl;}
.st-key-exemples button {padding: .85rem 1.05rem; min-height: 4.9rem; justify-content: flex-start; border-radius: .7rem;}
.st-key-exemples button > div, .st-key-exemples button > div > span {justify-content: flex-start; gap: .75rem; width: 100%;}
.st-key-exemples [data-testid="stIconMaterial"] {color: var(--accent); font-size: 1.35rem;}
.st-key-accueil {padding-top: min(8vh, 4.5rem);}
@media (max-width: 640px) {.st-key-accueil {padding-top: 0;} .block-container {padding-top: 3.75rem;} .st-key-exemples button {min-height: 0;}}
.st-key-conversations button {justify-content: flex-start; font-weight: 450; padding-block: .15rem;}
.st-key-conversations button > div {justify-content: flex-start;}
</style>
"""


def style() -> None:
    st.html(CSS)


def notice() -> str:
    return (
        "Information générale, qui ne remplace pas un conseil juridique ou fiscal. "
        f"Documents vérifiés le {consulted_on():%d/%m/%Y}."
    )


def signature() -> None:
    st.html('<p class="signature">Conçu par Aya Aouimeur</p>')


def footer() -> None:
    st.divider()
    st.caption(notice())
    signature()


def secret(name: str) -> str:
    """Clé lue dans l'environnement (.env) ou dans les secrets de Streamlit Cloud."""
    if value := os.environ.get(name):
        return value
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        return ""


# Quand le code change pendant que l'application tourne (mise à jour en ligne), Streamlit recharge les modules mais garde ses caches.
# Ce numéro change alors aussi : rien d'ancien ne reste en mémoire.
VERSION = id(build_search)


@st.cache_resource(max_entries=1)
def _engine(version: int) -> Future:
    """La recherche se prépare en arrière-plan : la page s'affiche tout de suite."""
    return ThreadPoolExecutor(1).submit(build_search)


def search_engine(wait: bool = True) -> Search | None:
    engine = _engine(VERSION)
    return engine.result() if wait else None


@st.cache_data
def passage_index() -> dict[str, Passage]:
    return {p.id: p for p in load_passages()}


def tidy(text: str) -> str:
    """Le signe final reste sur la même ligne que le dernier mot, comme le veut l'usage en français."""
    return re.sub(r" (?=[?!:;])", "\u00a0", text)


def plain(text: str) -> str:
    """Neutralise la mise en forme : le texte s'affiche tel quel, sans lien ni image."""
    return re.sub(r"([\\`*_{}\[\]<>#$~|!:])", r"\\\1", text)


def source_lines(sources: tuple[Source, ...]) -> str:
    parts = []
    for s in sources:
        when = f", page du {s.page:%d/%m/%Y}" if s.page else ""
        kind = "" if s.officiel else " (source non officielle)"
        parts.append(f"- [{plain(s.organisme)} : {plain(s.titre)}]({s.url}){when}{kind}")
    return "\n".join(parts)


def proof(*ids: str) -> None:
    """Affiche les règles utilisées par un simulateur, avec leurs sources."""
    index = passage_index()
    with st.expander("Règles utilisées et sources"):
        for i in ids:
            st.markdown(f"**{index[i].titre}**  \n{plain(index[i].texte)}\n\n{source_lines(index[i].sources)}")
