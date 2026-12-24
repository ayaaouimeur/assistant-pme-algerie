"""Page principale : poser une question, lire une réponse sourcée."""
from __future__ import annotations

import streamlit as st

from pme.assistant import Answer, ask
from pme.llm import Gemini, LLMError, QuotaError
from pme.text import language
from vues.commun import passage_index, plain, search_engine, secret, source_links

MAX_QUESTIONS = 15  # par visite, pour partager l'offre gratuite entre les visiteurs
EXEMPLES = [
    "Je suis graphiste indépendante : combien d'impôt vais-je payer ?",
    "Quel capital faut-il pour créer une SARL ?",
    "Je suis sans emploi : comment financer un projet de 6 millions de dinars ?",
    "Dois-je encore payer la TAP ?",
    "كيف أحصل على بطاقة المقاول الذاتي؟",
]


@st.cache_data(ttl=86_400, max_entries=500, show_spinner=False)
def cached_answer(question: str, previous: str) -> Answer:
    """Une même question ne consomme l'offre gratuite qu'une fois par jour."""
    return ask(question, search_engine(), Gemini(secret("GEMINI_API_KEY")), previous)


def reply(question: str, previous: str) -> dict:
    """Réponse rédigée ou, si le modèle est indisponible, les passages trouvés."""
    if secret("GEMINI_API_KEY"):
        try:
            return {"answer": cached_answer(question.strip(), previous), "note": ""}
        except QuotaError:
            note = "La limite gratuite est atteinte pour le moment. Voici les passages qui correspondent à votre question."
        except LLMError as error:
            note = f"{error} Voici les passages qui correspondent à votre question."
    else:
        note = "La rédaction des réponses n'est pas activée ici. Voici les passages qui correspondent à votre question."
    return {"answer": None, "note": note, "ids": [h.passage.id for h in search_engine()(question, 3, previous)]}


def show_passages(ids: list[str], numbered: bool) -> None:
    index = passage_index()
    for n, i in enumerate(ids, 1):
        p = index[i]
        with st.expander(f"{f'{n}. ' if numbered else ''}{p.titre}", icon=":material/description:"):
            st.markdown(f"{plain(p.texte)}\n\n{source_links(p)}")


def show(turn: dict, n: int) -> None:
    question, answer = turn["question"], turn["answer"]
    rtl = "arabe" if language(question) == "ar" else "texte"
    with st.container(key=f"question-{rtl}-{n}"), st.container(key=f"{rtl}-q-{n}"):
        st.markdown(plain(question))
    if answer is None:
        st.info(turn["note"], icon=":material/info:")
        show_passages(turn["ids"], numbered=False)
        return
    if answer.statut == "hors_sujet":
        st.info(
            "Je réponds seulement aux questions sur la création et la gestion d'une petite entreprise en Algérie.",
            icon=":material/info:",
        )
        return
    if answer.elements:
        with st.container(key=f"{rtl}-r-{n}"):
            for e in answer.elements:
                st.markdown(f"{plain(e.texte)} :small[:primary[{' '.join(f'({r})' for r in e.refs)}]]")
    if answer.statut in ("absent", "partiel"):
        lead = "Je n'ai pas trouvé la réponse dans mes documents." if answer.statut == "absent" else "À savoir :"
        rest = answer.manque or ("Contactez l'administration concernée." if answer.statut == "absent" else "")
        if answer.statut == "absent" or rest:
            st.warning(f"{lead} {plain(rest)}", icon=":material/help:")
    if answer.retires:
        st.caption("Une partie de la réponse a été retirée : sa preuve ne se trouvait pas dans les documents cités.")
    if answer.passages:
        st.markdown("**Passages cités**")
        show_passages([p.id for p in answer.passages], numbered=True)


st.title("Créer et gérer une petite entreprise en Algérie")
st.markdown(
    "Posez votre question en français, en arabe ou en anglais. Chaque réponse cite ses sources, "
    "et dit clairement quand elle ne sait pas."
)

turns = st.session_state.setdefault("turns", [])
remaining = MAX_QUESTIONS - len(turns)

# La zone de saisie est placée dans un conteneur : la page s'ouvre en haut, et non défilée jusqu'en bas.
with st.container():
    typed = st.chat_input(
        ("Une autre question…" if turns else "Votre question…") if remaining > 0 else "Vous avez atteint la limite de cette visite.",
        max_chars=400,
        disabled=remaining <= 0,
    )
    st.caption(
        "N'écrivez pas d'information personnelle : votre question est envoyée à Google Gemini, "
        "dont l'offre gratuite peut utiliser les textes reçus pour améliorer ses produits."
    )

picked = None
if not turns:
    st.subheader("Exemples de questions")
    with st.container(gap="small"):
        for i, example in enumerate(EXEMPLES):
            if st.button(example, key=f"exemple-{i}"):
                picked = example

if question := (typed or picked):
    with st.spinner("Je cherche dans les documents…"):
        previous = turns[-1]["question"] if turns else ""
        turns.append({"question": question, **reply(question, previous)})
    st.rerun()

# La réponse la plus récente s'affiche en premier, juste sous la zone de saisie.
for n in reversed(range(len(turns))):
    show(turns[n], n)
    st.space("medium")

if turns and st.button("Effacer la conversation", icon=":material/refresh:", type="tertiary"):
    turns.clear()
    st.rerun()
