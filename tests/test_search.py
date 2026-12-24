import pytest

from pme.search import Search


@pytest.fixture(scope="module")
def search():
    return Search()  # mots-clés seulement : aucun téléchargement nécessaire


@pytest.mark.parametrize("question, passage", [
    ("Dois-je encore payer la TAP ?", "regime-reel/la-tap-est-supprimee"),
    ("Quel est le taux de l'IFU ?", "ifu/taux-de-l-ifu"),
    ("L'ANSEJ existe toujours ?", "financement/ansej-anade-nesda-une-seule-agence"),
    ("Quel capital pour une SARL ?", "formes-juridiques/capital-minimum-d-une-sarl-ou-d-une-eurl"),
])
def test_finds_the_right_passage(search, question, passage):
    assert passage in [hit.passage.id for hit in search(question, 3)]


def test_follow_up_uses_the_previous_question(search):
    hits = search("Et pour la CASNOS ?", 5, previous="J'ai la carte d'auto-entrepreneur, quel impôt ?")
    assert "auto-entrepreneur/casnos-de-l-auto-entrepreneur" in [hit.passage.id for hit in hits]
