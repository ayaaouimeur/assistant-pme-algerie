"""Le contrôle des réponses : c'est lui qui empêche d'afficher une phrase sans preuve."""
from pme.assistant import ask, check
from pme.corpus import load_passages
from pme.search import Search

IFU = next(p for p in load_passages() if p.id == "ifu/taux-de-l-ifu")
TAP = next(p for p in load_passages() if p.id == "regime-reel/la-tap-est-supprimee")


def raw(*elements, statut="repondu", manque=""):
    return {"statut": statut, "elements": [{"texte": t, "passages": p} for t, p in elements], "manque": manque}


def test_keeps_a_proven_sentence():
    answer = check(raw(("Le taux est de 12 % pour les services.", [1])), [IFU], "Quel taux ?")
    assert answer.statut == "repondu" and len(answer.elements) == 1 and answer.retires == 0


def test_removes_a_number_absent_from_the_passage():
    answer = check(raw(("Le taux est de 12 % pour les services.", [1]), ("Le taux est de 17 %.", [1])), [IFU], "Quel taux ?")
    assert [e.texte for e in answer.elements] == ["Le taux est de 12 % pour les services."]
    assert answer.statut == "partiel" and answer.retires == 1


def test_removes_a_number_taken_from_another_passage():
    answer = check(raw(("Le taux est de 12 %.", [2])), [IFU, TAP], "Quel taux ?")
    assert answer.statut == "absent" and not answer.elements


def test_removes_a_missing_or_invented_citation():
    answer = check(raw(("Une phrase.", []), ("Une autre.", [9])), [IFU], "Question ?")
    assert answer.statut == "absent" and answer.retires == 2


def test_a_refusal_never_shows_sentences():
    answer = check(raw(("Voici une recette.", [1]), statut="hors_sujet"), [IFU], "Recette ?")
    assert not answer.elements and not answer.passages


def test_citations_are_renumbered_in_reading_order():
    answer = check(raw(("La TAP est supprimée.", [2]), ("Le taux est de 12 %.", [1])), [IFU, TAP], "Question ?")
    assert [e.refs for e in answer.elements] == [(1,), (2,)]
    assert [p.id for p in answer.passages] == [TAP.id, IFU.id]


def test_repeated_sentence_is_dropped():
    answer = check(raw(("Le taux de l'IFU est de 12 % pour les services.", [1]), ("Le taux de l'IFU est de 12 %.", [1])), [IFU], "?")
    assert len(answer.elements) == 1 and answer.retires == 0 and answer.statut == "repondu"


def test_arabic_answer_with_french_words_is_asked_again():
    class Fake:
        replies = [raw(("تتم de la demande عبر الإنترنت على موقع الوكالة", [1])), raw(("تقدم الطلبات عبر الإنترنت على موقع الوكالة (ANAE)", [1]))]

        def json(self, system, user, schema):
            return self.replies.pop(0), "faux-modele"

    answer = ask("كيف أحصل على بطاقة المقاول الذاتي؟ ANAE", Search(), Fake())
    assert answer.elements[0].texte.startswith("تقدم")


def test_unknown_format_is_treated_as_no_answer():
    assert check({"statut": "autre"}, [IFU], "?").statut == "absent"


def test_question_numbers_are_allowed():
    answer = check(raw(("Avec 3 000 000 DA de ventes, le taux est de 12 %.", [1])), [IFU], "Je vends pour 3 millions, quel taux ?")
    assert answer.retires == 0


def test_ask_sends_only_found_passages():
    class Fake:
        def json(self, system, user, schema):
            self.user = user
            return raw(("La TAP est supprimée.", [1])), "faux-modele"

    llm = Fake()
    answer = ask("Dois-je payer la TAP ?", Search(), llm, k=2)
    assert answer.modele == "faux-modele"
    assert "[2]" in llm.user and "[3]" not in llm.user
    assert "Langue de la réponse : français" in llm.user
