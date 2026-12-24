"""Simulateurs. Les règles viennent des fiches ; chaque résultat indique le passage qui les prouve."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


def dinars(amount) -> int:
    return int(Decimal(amount).quantize(Decimal(1), ROUND_HALF_UP))


ACTIVITES = {
    "Production ou vente de biens": Decimal("0.05"),
    "Services et autres activités": Decimal("0.12"),
    "Auto-entrepreneur": Decimal("0.005"),
}
SNMG = 24_000


@dataclass(frozen=True)
class Ifu:
    eligible: bool
    plafond: int
    calcule: int
    minimum: int
    du: int
    tranches: tuple[int, ...]


def ifu(chiffre_affaires: int, activite: str) -> Ifu:
    auto = activite == "Auto-entrepreneur"
    plafond, minimum = (5_000_000, 10_000) if auto else (8_000_000, 30_000)
    calcule = dinars(chiffre_affaires * ACTIVITES[activite])
    du = max(calcule, minimum)
    # Le minimum se paie en une fois ; au-delà, 50 % en juin, 25 % en septembre, 25 % en décembre.
    if calcule <= minimum:
        tranches = (du,)
    else:
        quart = dinars(Decimal(du) / 4)
        tranches = (du - 2 * quart, quart, quart)
    return Ifu(chiffre_affaires <= plafond, plafond, calcule, minimum, du, tranches)


IBS = {
    "Production de biens": Decimal("0.19"),
    "Bâtiment, travaux publics, hydraulique, tourisme": Decimal("0.23"),
    "Commerce, services et autres": Decimal("0.26"),
}
IBS_MINIMUM = 10_000
IRG = ((240_000, 0), (480_000, 23), (960_000, 27), (1_920_000, 30), (3_840_000, 33), (None, 35))


def ibs(benefice: int, activite: str) -> int:
    return max(dinars(max(benefice, 0) * IBS[activite]), IBS_MINIMUM)


def irg(benefice: int) -> int:
    """Barème annuel par tranches : chaque taux ne s'applique qu'à la part située dans sa tranche."""
    total, bas = Decimal(0), 0
    for haut, taux in IRG:
        part = max(0, (benefice if haut is None else min(benefice, haut)) - bas)
        total += Decimal(part) * taux / 100
        bas = haut or bas
    return dinars(total)


def salaire(brut: int) -> tuple[int, int, int]:
    """Retenue du salarié (9 %), part de l'employeur (25 %) et coût total pour l'entreprise, avant IRG."""
    retenue, employeur = dinars(brut * Decimal("0.09")), dinars(brut * Decimal("0.25"))
    return retenue, employeur, brut + employeur


def casnos(assiette: int) -> tuple[int, int]:
    """Assiette retenue et cotisation annuelle : 15 %, entre 12 fois le SNMG et 20 fois ce montant."""
    plancher = 12 * SNMG
    retenue = min(max(assiette, plancher), 20 * plancher)
    return retenue, dinars(retenue * Decimal("0.15"))


NESDA = {
    "Étudiant ou sans emploi": (5, 25, 70),
    "Autre porteur de projet, dans le Sud": (10, 20, 70),
    "Autre porteur de projet, Hauts-Plateaux et zones spécifiques": (12, 18, 70),
    "Autre porteur de projet, autres régions": (15, 15, 70),
    "Financement mixte, sans banque": (50, 50, 0),
}
ANGEM = (1, 29, 70)


def financement(cout: int, parts: tuple[int, int, int]) -> tuple[int, int, int]:
    """Apport personnel, prêt de l'agence, crédit bancaire. La somme est toujours égale au coût."""
    agence, banque = (dinars(Decimal(cout) * p / 100) for p in parts[1:])
    return cout - agence - banque, agence, banque


def prix(cout: int, marge_sur_prix: int, tva: int) -> tuple[int, int, int]:
    """Prix hors taxe, prix toutes taxes, bénéfice par unité. La marge est exprimée en part du prix de vente."""
    ht = Decimal(cout) / (1 - Decimal(marge_sur_prix) / 100)
    return dinars(ht), dinars(ht * (100 + tva) / 100), dinars(ht) - cout
