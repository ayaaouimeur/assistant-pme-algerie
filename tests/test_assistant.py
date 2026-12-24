"""La conversation, avec un faux modèle : mémoire, outils, contrôle, pannes."""
import pytest

from pme.assistant import Line, Reply, Step, converse, system_prompt
from pme.llm import LLMError, ModelBusy, QuotaError
from pme.search import Search

SEARCH = Search()


class Fake:
    """Joue des réponses écrites d'avance. Une réponse est un texte, une demande d'outil ou une panne."""

    def __init__(self, *replies, models=("m1",)):
        self.replies, self.models, self.calls = list(replies), models, []

    def stream(self, model, system, contents, tools=None):
        self.calls.append((model, system, [dict(c) for c in contents], tools))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, dict):
            yield {"functionCall": {"id": "a1", **reply}, "thoughtSignature": "sig"}
        else:
            for i in range(0, len(reply), 7):
                yield {"text": reply[i:i + 7]}


def talk(message, llm, history=()):
    events = list(converse(message, list(history), SEARCH, llm))
    return events[-1], events[:-1]


def test_answer_is_checked_line_by_line_and_sources_are_numbered():
    reply, events = talk("Dois-je payer la TAP ?", Fake("Non, la TAP est supprimée [1].\n\nVous paierez 99 % [1].\n@@ documents | Et la TVA ? | Et l'IBS ?"))
    assert reply.texte == "Non, la TAP est supprimée. [1]"
    assert [r.id for r in reply.refs] == ["regime-reel/la-tap-est-supprimee"]
    assert reply.suite == ["Et la TVA ?", "Et l'IBS ?"] and len(reply.retires) == 1 and reply.statut == "documents"
    assert "".join(e.text for e in events if isinstance(e, Line)) == reply.texte


def test_greeting_gets_a_human_reply_without_documents():
    llm = Fake("Bonjour ! Que puis-je faire pour vous ?\n@@ conversation")
    reply, _ = talk("Bonjour", llm)
    assert reply.texte.startswith("Bonjour") and reply.statut == "conversation" and len(reply.suite) == 3
    assert "PASSAGES TROUVÉS\n\naucun" in llm.calls[0][2][-1]["parts"][0]["text"]


def test_memory_previous_messages_and_proofs_are_sent_again():
    first, _ = talk("Quel impôt pour un auto-entrepreneur ?", Fake("Le taux est de 0,5 % [1].\n@@ documents"))
    llm = Fake("Pour 2 000 000 DA, le minimum est de 10 000 DA [1].\n@@ documents")
    talk("et pour 2 millions ?", llm, [first])
    contents = llm.calls[0][2]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert contents[0]["parts"][0]["text"] == "Quel impôt pour un auto-entrepreneur ?"
    assert "[1]" not in contents[1]["parts"][0]["text"]
    assert first.refs[0].texte in contents[2]["parts"][0]["text"]


def test_calculation_is_done_by_a_tool():
    call = {"name": "impot_ifu", "args": {"chiffre_affaires_annuel": 4_000_000, "activite": "Auto-entrepreneur"}}
    llm = Fake(call, "Vous paierez **20 000 DA** par an.\n@@ documents")
    reply, events = talk("je gagne 4 millions avec ma carte, combien d'impôt ?", llm)
    assert reply.texte == "Vous paierez **20 000 DA** par an. [1]" and reply.refs[0].kind == "calcul"
    assert Step("Je fais le calcul") in events
    model_turn, result = llm.calls[1][2][-2:]
    assert model_turn["parts"][0]["thoughtSignature"] == "sig"
    assert result["parts"][0]["functionResponse"]["id"] == "a1" and "20 000 DA" in str(result)


def test_link_is_given_and_an_invented_link_is_not():
    good, _ = talk("le site ?", Fake("C'est ici : [anae.dz](https://anae.dz/fr/).\n@@ documents"))
    assert "(https://anae.dz/fr/)" in good.texte and good.statut == "documents"
    bad, _ = talk("le site ?", Fake("C'est ici : https://faux-site.dz\n@@ documents", "Je n'ai pas cette adresse.\n@@ absent"))
    assert bad.texte == "Je n'ai pas cette adresse." and bad.statut == "absent"


def test_answer_without_its_beginning_is_rewritten():
    llm = Fake("Vous paierez 77 777 DA.\nLe paiement se fait à la recette des impôts.\n@@ documents", "Dites-moi votre chiffre d'affaires.\n@@ conversation")
    reply, _ = talk("combien ?", llm)
    assert reply.texte == "Dites-moi votre chiffre d'affaires."
    assert "77 777" in str(llm.calls[1][2][-2]) and "refusé" in str(llm.calls[1][2][-1])


def test_message_left_unanswered_is_answered_with_the_next_one():
    llm = Fake("D'accord.\n@@ conversation")
    talk("et la CASNOS ?", llm, [Reply("Quel impôt pour un auto-entrepreneur ?", statut="interrompue")])
    contents = llm.calls[0][2]
    assert [c["role"] for c in contents] == ["user"]
    assert "Quel impôt pour un auto-entrepreneur ?\net la CASNOS ?" in contents[0]["parts"][0]["text"]


def test_nothing_provable_gives_a_clear_message():
    reply, _ = talk("Quel est le prix ?", Fake("C'est 77 777 DA.", "C'est 88 888 DA."))
    assert reply.statut == "absent" and "Je n'ai pas trouvé" in reply.texte


def test_status_follows_the_proofs_not_the_model():
    assert talk("Une idée de nom ?", Fake("Pourquoi pas « Douceurs » ?\n@@ documents"))[0].statut == "conseil"
    assert talk("La TAP ?", Fake("La TAP est supprimée [1].\n@@ conseil"))[0].statut == "documents"


def test_short_follow_up_keeps_the_language():
    before = Reply("كم الضريبة؟", "…", langue="ar")
    llm = Fake("نعم.\n@@ conversation")
    talk("2 millions", llm, [before])
    assert "Langue de la réponse : arabe" in llm.calls[0][2][-1]["parts"][0]["text"]
    assert "المقاول الذاتي" in llm.calls[0][1]


def test_french_words_left_in_arabic_are_translated():
    llm = Fake("مدة délai المعالجة قصيرة.\n@@ conversation", "مدة المعالجة قصيرة.")
    assert talk("كم المدة؟", llm)[0].texte == "مدة المعالجة قصيرة."


def test_answer_in_the_wrong_language_is_rewritten():
    llm = Fake("Vous devez vous inscrire au registre du commerce.\n@@ documents", "عليك التسجيل في السجل التجاري.\n@@ documents")
    assert talk("أريد فتح محل ملابس", llm)[0].texte == "عليك التسجيل في السجل التجاري."


def test_suggestions_are_clean():
    llm = Fake("Bonjour !\n@@ conversation | Quel est | Quel est votre métier ? | comment déclarer mes ventes | كيف أصرح برقم أعمالي")
    assert talk("dites-moi", llm)[0].suite == ["Comment déclarer mes ventes ?", "كيف أصرح برقم أعمالي؟"]


def test_suggestions_without_their_marker_do_not_leak_into_the_answer():
    llm = Fake("La TAP est supprimée [1].\n\n[anae.dz](https://anae.dz/fr/) | Comment réserver un nom ? | Quels documents préparer ?")
    reply, _ = talk("La TAP ?", llm)
    assert reply.texte == "La TAP est supprimée. [1]" and reply.suite == ["Comment réserver un nom ?", "Quels documents préparer ?"]


def test_busy_model_is_replaced_and_total_failure_is_explained():
    reply, _ = talk("Bonjour", Fake(ModelBusy(), "Bonjour !\n@@ conversation", models=("m1", "m2")))
    assert reply.modele == "m2"
    with pytest.raises(QuotaError):
        talk("Bonjour", Fake(ModelBusy(quota=True), ModelBusy(), models=("m1", "m2")))
    with pytest.raises(LLMError):
        talk("Bonjour", Fake(ModelBusy()))


def test_the_prompt_lists_every_official_site():
    from pme.corpus import load_sites

    assert all(s.url in system_prompt() for s in load_sites())
