from pme import calc, outils
from pme.controle import check_line
from pme.search import Search
from pme.text import claims, numbers


def test_income_tax_by_brackets():
    assert calc.irg(240_000) == 0
    assert calc.irg(480_000) == 55_200
    assert calc.irg(2_000_000) == 55_200 + 129_600 + 288_000 + 26_400
    assert calc.irg(5_000_000) == 55_200 + 129_600 + 288_000 + 633_600 + 406_000


def test_company_tax_has_a_minimum():
    assert calc.ibs(5_000_000, "Commerce, services et autres") == 1_300_000
    assert calc.ibs(-200_000, "Production de biens") == 10_000


def test_cost_of_an_employee():
    assert calc.salaire(40_000) == (3_600, 10_000, 50_000)


def test_every_declared_tool_runs_and_proves_its_own_numbers():
    samples = {
        "chercher": {"requete": "taux de l'IFU"}, "chercher_activite": {"metier": "photographe"},
        "impot_ifu": {"chiffre_affaires_annuel": 3_000_000, "activite": "Services et autres activités"},
        "impot_societe": {"benefice_annuel": 1_000_000, "activite": "Production de biens"}, "impot_entreprise_individuelle": {"benefice_annuel": 1_000_000},
        "cotisation_casnos": {"revenu_annuel": 600_000}, "cout_salarie": {"salaire_brut_mensuel": 40_000},
        "financement": {"organisme": "ANGEM", "cout_projet": 500_000}, "prix_de_vente": {"cout_unitaire": 800, "marge_pourcent": 30, "tva": "19"},
    }
    assert set(samples) == {d["name"] for d in outils.DECLARATIONS}
    for name, args in samples.items():
        found = outils.run(name, args, Search())
        assert found and all(r.sources for r in found), name
        if name not in ("chercher", "chercher_activite"):
            result = found[0].texte.split("\n")[1]
            assert claims(result) <= numbers(found[0].texte)
            assert not check_line(result, found)[2], name


def test_impossible_arguments_never_crash():
    for name, args in [("impot_ifu", {}), ("impot_ifu", {"chiffre_affaires_annuel": -5, "activite": "x"}), ("inconnu", {}), ("financement", {"organisme": "NESDA", "cout_projet": 1, "situation": "?"})]:
        assert outils.run(name, args, Search()) == []


def test_project_above_the_ceiling_is_refused():
    assert "dépasse le maximum de 10 000 000 DA" in outils.financement("NESDA", 20_000_000).texte


def test_activity_list():
    rows, vectors = outils.activites(), outils._activity_vectors()
    assert len(rows) == len(vectors) > 1500
    assert "Photographe (" in outils.chercher_activite("photographe").texte


def test_flat_tax_always_comes_with_its_exclusions():
    for found in (
        outils.run("impot_ifu", {"chiffre_affaires_annuel": 3_000_000, "activite": "Services et autres activités"}, Search()),
        outils.run("chercher", {"requete": "minimum d'IFU à payer"}, Search()),
    ):
        assert any("agences de publicité et de communication" in r.texte for r in found)
    assert Search()("J'ai une agence de com, ai-je droit au forfait ?", 7)[0].passage.id == outils.EXCLUSIONS
