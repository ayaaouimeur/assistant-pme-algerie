import pytest

from pme import calc
from pme.corpus import load_passages
from pme.text import numbers

TEXTS = {p.id: p.texte for p in load_passages()}


def test_ifu_in_three_payments():
    r = calc.ifu(3_000_000, "Services et autres activités")
    assert r.du == 360_000 and r.tranches == (180_000, 90_000, 90_000)


@pytest.mark.parametrize("activite, minimum", [("Services et autres activités", 30_000), ("Auto-entrepreneur", 10_000)])
def test_ifu_minimum_is_paid_once(activite, minimum):
    r = calc.ifu(0, activite)
    assert r.du == minimum and r.tranches == (minimum,)


def test_ifu_ceiling():
    assert calc.ifu(8_000_000, "Production ou vente de biens").eligible
    assert not calc.ifu(8_000_001, "Production ou vente de biens").eligible
    assert not calc.ifu(5_000_001, "Auto-entrepreneur").eligible


def test_casnos_floor_and_ceiling():
    assert calc.casnos(0) == (288_000, 43_200)
    assert calc.casnos(600_000) == (600_000, 90_000)
    assert calc.casnos(10**9) == (5_760_000, 864_000)


@pytest.mark.parametrize("parts", [*calc.NESDA.values(), calc.ANGEM])
@pytest.mark.parametrize("cout", [50_000, 999_999, 3_333_333, 10_000_000])
def test_financing_parts_add_up(parts, cout):
    assert sum(parts) == 100
    assert sum(calc.financement(cout, parts)) == cout


def test_price_keeps_the_margin():
    ht, ttc, gain = calc.prix(800, 40, 19)
    assert (ht, ttc, gain) == (1333, 1587, 533)


@pytest.mark.parametrize("passage, values", [
    ("ifu/taux-de-l-ifu", {5, 12}),
    ("ifu/minimum-d-ifu-a-payer", {30_000}),
    ("auto-entrepreneur/impot-et-plafond-de-l-auto-entrepreneur", {5_000_000, 10_000}),
    ("social/montant-de-la-cotisation-casnos", {15, 43_200}),
    ("auto-entrepreneur/casnos-de-l-auto-entrepreneur", {24_000}),
    ("financement/apport-personnel-demande-par-la-nesda", {5, 10, 12, 15}),
])
def test_simulators_and_documents_agree(passage, values):
    """Si une fiche change, le simulateur doit changer aussi."""
    assert values <= numbers(TEXTS[passage])
