"""Page principale : la conversation."""
from __future__ import annotations

import logging
import re
import time
from datetime import date

import streamlit as st

from pme.assistant import Line, Reply, Step, converse
from pme.controle import Ref
from pme.corpus import load_sites
from pme.llm import Gemini, LLMError, QuotaError
from pme.text import keywords
from vues.commun import VERSION, notice, passage_index, plain, search_engine, secret, signature, source_lines, tidy

log = logging.getLogger(__name__)
MAX_MESSAGES = 40  # par visite, pour partager l'offre gratuite entre les visiteurs
EXEMPLES = [
    (":material/rocket_launch:", "Je suis graphiste. Par où commencer pour travailler à mon compte ?"),
    (":material/calculate:", "Je vends pour 3 millions de dinars par an. Combien d'impôt ?"),
    (":material/account_balance:", "Je suis sans emploi. Comment financer un projet de 6 millions de dinars ?"),
    (":material/link:", "كيف أحصل على بطاقة المقاول الذاتي؟"),
]
MOTS = {
    "fr": {"sources": "Sources", "conseil": "Conseil général, sans source officielle.", "retire": "J'ai retiré ce que je ne pouvais pas prouver.", "cherche": "Je cherche dans les documents", "stop": "Réponse interrompue.", "message": "Votre message…"},
    "en": {"sources": "Sources", "conseil": "General advice, not from an official source.", "retire": "I removed what I couldn't prove.", "cherche": "Searching the documents", "stop": "Answer stopped.", "message": "Your message…"},
    "ar": {"sources": "المصادر", "conseil": "نصيحة عامة، ليست من مصدر رسمي.", "retire": "حذفت ما لم أستطع إثباته.", "cherche": "أبحث في الوثائق", "stop": "توقفت الإجابة.", "message": "رسالتك…"},
}
state = st.session_state
state.setdefault("chats", [[]])
state.setdefault("current", 0)
state.setdefault("pending", None)
state.setdefault("draft", None)
search_engine(wait=False)  # commence à se préparer pendant que la personne lit la page


@st.cache_resource(max_entries=1)
def first_answers(version: int) -> dict:
    """Réponses aux premières questions du jour : une question déjà posée ne consomme pas l'offre gratuite."""
    return {}


@st.cache_resource(max_entries=2)
def model(key: str, version: int) -> Gemini:
    return Gemini(key)


def written(turn) -> bool:
    """Réponse rédigée, par opposition au dictionnaire de secours. Ne dépend pas de la classe : une mise à jour en ligne la recharge."""
    return not isinstance(turn, dict)


def script(text: str) -> str:
    """Sens d'écriture : « ar » de droite à gauche, « fr » sinon."""
    return "ar" if re.search("[\u0600-\u06ff]", text) else "fr"


# ---------------------------------------------------------------- affichage

def rich(text: str, refs: list[Ref]) -> str:
    """Garde le gras, les listes et les liens contrôlés ; le reste s'affiche tel quel. [1] devient un lien vers la source."""
    text = re.sub(r"([\\`<$~|])", r"\\\1", text)
    text = re.sub(r":(?=[\w-]+[:\[])", r"\\:", text)

    def chip(match: re.Match) -> str:
        n = int(match.group(1))
        ref = refs[n - 1]
        name = (ref.titre if ref.kind != "passage" else f"{ref.sources[0].organisme}, {ref.titre}").replace('"', "'")
        return f'[{n}]({ref.sources[0].url} "Source {n} : {name}")'

    return re.sub(r"\[(\d+)\](?!\()", chip, text)


def show_question(text: str, langue: str, n: str) -> None:
    with st.container(key=f"question-{langue}-{n}"):
        st.markdown(plain(tidy(text)), width="content")


def show_sources(refs: list[Ref], langue: str) -> None:
    if not refs:
        return
    icon = ":material/calculate:" if refs[0].kind == "calcul" else ":material/description:"
    with st.expander(f"{MOTS[langue]['sources']} ({len(refs)})", icon=icon):
        for n, ref in enumerate(refs, 1):
            body = "  \n".join(plain(line) for line in ref.texte.splitlines()[1:])
            st.markdown(f"**{n}. {plain(ref.titre)}**\n\n{body}\n\n{source_lines(ref.sources)}")


def show_reply(reply: Reply, n: str, last: bool) -> None:
    if not reply.texte and not last:
        return  # la personne a écrit la suite avant la réponse, qui portera sur les deux messages
    words = MOTS[reply.langue]
    with st.container(key=f"reponse-{reply.langue}-{n}"):
        st.markdown(rich(reply.texte, reply.refs))
        if reply.statut == "conseil" and len(reply.texte) > 160:
            st.caption(words["conseil"])
        if reply.statut == "interrompue":
            st.caption(words["stop"])
        if reply.retires:
            st.caption(words["retire"])
        show_sources(reply.refs, reply.langue)


def show_fallback(turn: dict) -> None:
    """Sans modèle disponible : les passages et les sites qui correspondent, plutôt qu'une page vide."""
    st.info(turn["note"], icon=":material/info:")
    for site in turn["sites"]:
        short = re.sub(r"^https?://(www\.)?|/$", "", site.url)
        st.markdown(f"**{plain(site.nom)}** : [{short}]({site.url})  \n{plain(site.usage)}")
    for i in turn["ids"]:
        p = passage_index()[i]
        with st.expander(p.titre, icon=":material/description:"):
            st.markdown(f"{plain(p.texte)}\n\n{source_lines(p.sources)}")


# ---------------------------------------------------------------- réponse

def fallback(question: str, note: str) -> dict:
    wanted = set(keywords(question, expand=True)) - set(keywords("site lien adresse officiel web internet"))
    scored = [(len(wanted & set(keywords(f"{s.nom} {s.usage}"))), s) for s in load_sites()]
    best = max((n for n, _ in scored), default=0)
    sites = [s for n, s in scored if n and n == best][:2] if re.search(r"\b(site|lien|adresse|link|website|inscri\w+)\b|موقع|رابط", question, re.I) else []
    return {"question": question, "note": note, "sites": sites, "ids": [h.passage.id for h in search_engine()(question, 3)]}


def answer(question: str, history: list[Reply]) -> Reply | dict:
    """Affiche la réponse au fur et à mesure, ligne contrôlée par ligne contrôlée."""
    if not (key := secret("GEMINI_API_KEY")):
        return fallback(question, "La rédaction des réponses n'est pas activée ici. Voici ce que j'ai trouvé dans les documents.")
    memo, memo_key = first_answers(VERSION), (date.today(), question.strip().lower())
    if not history and memo_key in memo:
        return memo[memo_key]
    state.draft = Reply(question, statut="interrompue")
    langue = script(question)
    with st.container(key=f"reponse-{langue}-en-cours"):
        area = st.empty()
        area.html(f'<div class="etape" role="status">{MOTS[langue]["cherche"]}</div>')
        shown = ""
        try:
            for event in converse(question, history, search_engine(), model(key, VERSION)):
                if isinstance(event, Step) and not shown:
                    area.html(f'<div class="etape" role="status">{event.text.replace("&", "&amp;").replace("<", "&lt;")}</div>')
                elif isinstance(event, Line):
                    state.draft.texte += event.text
                    # Pendant l'écriture, les numéros de source sont masqués : ils deviennent des liens à la fin.
                    for piece in re.findall(r"\s*\[[^\]]*\]\([^)]*\)\S*|\s*\S+", rich(re.sub(r"\s?\[\d+\](?!\()", "", event.text), [])):
                        shown += piece
                        area.markdown(shown)
                        time.sleep(0.012)
                elif isinstance(event, Reply):
                    reply = event
        except QuotaError:
            area.empty()
            return fallback(question, "La limite gratuite est atteinte pour le moment. Réessayez dans une minute. En attendant, voici ce que j'ai trouvé dans les documents.")
        except LLMError as error:
            area.empty()
            return fallback(question, f"{error} Voici ce que j'ai trouvé dans les documents.")
        except Exception:  # noqa: BLE001 - une panne imprévue ne doit jamais laisser la personne sans réponse
            log.exception("Réponse impossible")
            area.empty()
            return fallback(question, "Je n'ai pas pu rédiger de réponse cette fois. Réessayez. En attendant, voici ce que j'ai trouvé dans les documents.")
    if not history and reply.statut in ("documents", "conversation"):
        if len(memo) > 300:
            memo.clear()
        memo[memo_key] = reply
    return reply


# ---------------------------------------------------------------- page

turns = state.chats[state.current]
if state.draft is not None:  # la personne a arrêté la réponse précédente
    turns.append(state.draft)
    state.draft = None


def title(chat: list) -> str:
    first = chat[0].question if written(chat[0]) else chat[0]["question"]
    return first if len(first) <= 34 else first[:33].rstrip() + "…"


def transcript(chat: list) -> str:
    out = []
    for t in chat:
        if written(t):
            links = "\n".join(f"[{i}] {r.titre} : {r.sources[0].url}" for i, r in enumerate(t.refs, 1))
            out.append(f"Vous : {t.question}\n\nAssistant : {t.texte.replace('**', '')}" + (f"\n\nSources\n{links}" if links else ""))
    return "\n\n---\n\n".join(out) + f"\n\n{notice()}\n"


with st.sidebar:
    if st.button("Nouvelle conversation", icon=":material/edit_square:", width="stretch", disabled=not turns):
        if state.chats[-1]:
            state.chats.append([])
        state.current = len(state.chats) - 1
        st.rerun()
    past = [i for i, chat in enumerate(state.chats) if chat]
    if past:
        with st.container(key="conversations", gap="xxsmall"):
            for i in reversed(past):
                if st.button(plain(title(state.chats[i])), key=f"chat-{i}", type="tertiary", width="stretch", disabled=i == state.current):
                    state.current = i
                    st.rerun()
    if any(written(t) for t in turns):
        st.download_button("Télécharger la conversation", transcript(turns), "conversation-pme.txt", icon=":material/download:", width="stretch")
    st.caption(f"{notice()} Vos conversations disparaissent quand vous fermez la page.")
    if turns or state.pending:  # sur l'accueil, la signature est en bas de la page
        signature()

count = sum(len(chat) for chat in state.chats)
full = count >= MAX_MESSAGES
spoken = turns[-1].langue if turns and written(turns[-1]) else script(state.pending or "")
hint = "Posez votre question"
if full:
    hint = "Vous avez atteint la limite de cette visite."
elif turns or state.pending:
    hint = MOTS[spoken]["message"]

# Des emplacements fixes : l'accueil et les propositions disparaissent dès qu'une question est envoyée.
home, thread, following = st.empty(), st.container(), st.empty()
typed = None

if not turns and not state.pending:
    with home.container(key="accueil"):
        st.title("Parlons de votre entreprise")
        st.markdown(
            "Création, impôts, financement, CASNOS : je réponds d'après les pages officielles algériennes, "
            "je fais les calculs et je vous donne les bons liens. Écrivez en français, en arabe ou en anglais."
        )
        typed = st.chat_input(hint, max_chars=600, disabled=full, key="premier")
        with st.container(key="exemples"):
            columns = st.columns(2, gap="small")
            for i, (icon, example) in enumerate(EXEMPLES):
                if columns[i % 2].button(tidy(example), icon=icon, key=f"exemple-{i}", width="stretch", disabled=full):
                    typed = example
        st.caption(
            "N'écrivez pas d'information personnelle : vos messages sont envoyés à Google Gemini, "
            "dont l'offre gratuite peut utiliser les textes reçus pour améliorer ses produits."
        )
        signature()
else:
    home.empty()
    typed = st.chat_input(hint, max_chars=600, disabled=full, key="message", submit_mode="stop")

with thread:
    for n, turn in enumerate(turns):
        if written(turn):
            show_question(turn.question, script(turn.question), str(n))
            show_reply(turn, str(n), n + 1 == len(turns) and not state.pending)
        else:
            show_question(turn["question"], script(turn["question"]), str(n))
            show_fallback(turn)
    if state.pending:
        following.empty()
        question, state.pending = state.pending, None
        show_question(question, script(question), "en-cours")
        result = answer(question, [t for t in turns if written(t)])
        state.draft = None
        turns.append(result)
        st.rerun()

if turns and written(turns[-1]) and turns[-1].suite and not full:
    last = turns[-1]
    with following.container(key=f"suite-{last.langue}-{len(turns)}", horizontal=True, gap="small"):
        for i, suggestion in enumerate(last.suite):
            if st.button(plain(tidy(suggestion)), key=f"suite-{state.current}-{len(turns)}-{i}"):
                typed = suggestion

if typed:
    state.pending = typed
    st.rerun()

