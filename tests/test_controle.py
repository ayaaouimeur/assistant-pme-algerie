"""Le contrôle : c'est lui qui empêche d'afficher un chiffre sans preuve ou un lien inventé."""
import pytest

from pme.controle import check_line
from pme.corpus import load_passages
from pme.outils import passage_ref

INDEX = {p.id: passage_ref(p) for p in load_passages()}
IFU, TAP = INDEX["ifu/taux-de-l-ifu"], INDEX["regime-reel/la-tap-est-supprimee"]


def test_keeps_a_proven_sentence_and_puts_the_citation_after_it():
    assert check_line("Le taux est de **12 %** pour les services [1].", [IFU]) == ("Le taux est de **12 %** pour les services. [1]", [1], [])
    assert check_line("Le taux est de 12 %. [1]", [IFU])[0] == "Le taux est de 12 %. [1]"


def test_removes_only_the_sentence_with_an_unproven_number():
    text, used, dropped = check_line("Le taux est de 12 % [1]. Il passera à 17 % [1].", [IFU])
    assert text == "Le taux est de 12 %. [1]" and used == [1] and len(dropped) == 1


def test_forgotten_citation_is_added_when_a_document_proves_the_number():
    assert check_line("Le taux est de 12 % pour les services.", [TAP, IFU])[:2] == ("Le taux est de 12 % pour les services. [2]", [2])


def test_invented_citation_is_not_shown():
    assert check_line("La TAP est supprimée [9].", [TAP]) == ("La TAP est supprimée.", [], [])


def test_same_proof_is_cited_once_per_paragraph():
    assert check_line("La TAP est supprimée [1]. Vous ne la payez plus [1].", [TAP])[0] == "La TAP est supprimée. Vous ne la payez plus. [1]"


def test_numbers_already_in_the_conversation_need_no_proof():
    assert not check_line("Avec 3 000 000 DA de ventes, voici la règle.", [], "Je vends pour 3 millions")[2]


@pytest.mark.parametrize("line", ["Voici les 3 étapes :", "Il y a deux options.", "1. Créez votre compte.", "- Choisissez un nom."])
def test_counting_words_and_lists_are_not_claims(line):
    assert check_line(line, []) == (line, [], [])


@pytest.mark.parametrize("line", ["Le délai est de trois mois.", "Il faut 9 associés.", "Comptez 40 000 DA."])
def test_unproven_facts_are_removed(line):
    assert check_line(line, [TAP])[0] == ""


def test_known_links_are_kept_and_domains_become_links():
    link = "Inscrivez-vous sur [anae.dz](https://anae.dz/user/ae/register)."
    assert check_line(link, [])[0] == link
    assert check_line("Le site est anae.dz.", [])[0] == "Le site est [anae.dz](https://anae.dz/fr/)."
    assert check_line("Voir https://www.nesda.dz", [])[0] == "Voir [nesda.dz](https://www.nesda.dz/)"


@pytest.mark.parametrize("line", [
    "Allez sur [ce site](https://anae-dz.com/inscription).", "Allez sur https://anae.dz/faux-formulaire.", "Le site est carte-ae.dz.", "Le site est carte-ae.info.", "Écrivez à aide@anae.dz.",
])
def test_unknown_links_and_addresses_are_removed(line):
    assert check_line(line, [])[0] == ""


def test_images_and_titles_are_flattened():
    assert check_line("## La TAP est supprimée [1]", [TAP])[0] == "La TAP est supprimée [1]"
    assert "![" not in check_line("![x](https://exemple.com/a.png) Bonjour", [])[0]


def test_no_stray_comma_after_removing_citations():
    assert check_line("La TAP est supprimée [1], [1].", [TAP])[0] == "La TAP est supprimée. [1]"
    assert check_line("Écrivez à l'agence, puis attendez [1].", [TAP])[0] == "Écrivez à l'agence, puis attendez. [1]"


def test_a_link_label_cannot_show_another_address():
    assert check_line("Voir [impots.gov.dz](https://www.mfdgi.gov.dz/fr/).", [])[0] == "Voir [mfdgi.gov.dz](https://www.mfdgi.gov.dz/fr/)."
    assert "[anae.dz/user/ae/register]" in check_line("Voir [anae.dz/user/ae/register](https://anae.dz/user/ae/register).", [])[0]
