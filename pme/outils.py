"""Outils que le modèle peut demander : chercher encore, vérifier une activité, calculer. Le calcul est fait ici, jamais par le modèle."""
from __future__ import annotations

import csv
from functools import lru_cache

import numpy as np

from . import calc
from .controle import Ref
from .corpus import CORPUS, load_passages, load_sources
from .search import Search
from .text import keywords, normalize


def da(amount) -> str:
    return f"{int(amount):,}".replace(",", " ") + " DA"


def _month(amount: int) -> str:
    return f"soit en moyenne {da(calc.dinars(amount / 12))} par mois"


def passage_ref(p) -> Ref:
    return Ref(p.id, "passage", p.titre, p.contenu, p.sources)


EXCLUSIONS = "ifu/activites-exclues-de-l-ifu"


def with_exclusions(refs: list[Ref]) -> list[Ref]:
    """Dès qu'il est question de l'IFU, la liste des activités exclues accompagne les preuves : sinon, le modèle peut dire oui à tort."""
    if any(r.id.startswith("ifu/") for r in refs) and all(r.id != EXCLUSIONS for r in refs):
        return [*refs, passage_ref(_by_id()[EXCLUSIONS])]
    return refs


@lru_cache
def _by_id() -> dict:
    return {p.id: p for p in load_passages()}


def _calcul(titre: str, texte: str, *rules: str) -> Ref:
    """Un calcul garde les règles qui le prouvent et leurs sources."""
    passages = [_by_id()[r] for r in rules]
    sources = tuple(dict.fromkeys(s for p in passages for s in p.sources))
    regles = "\n".join(f"Règle : {p.texte}" for p in passages)
    return Ref(f"calcul/{normalize(titre + texte)[:120]}", "calcul", titre, f"{titre}\n{texte}\n{regles}", sources)


# ---------------------------------------------------------------- calculs

def impot_ifu(chiffre_affaires_annuel: int, activite: str) -> Ref:
    r = calc.ifu(int(chiffre_affaires_annuel), activite)
    ca = da(chiffre_affaires_annuel)
    if not r.eligible:
        texte = f"Avec {ca} de chiffre d'affaires par an, le plafond de {da(r.plafond)} est dépassé : pas d'IFU, passage au régime réel (impôt sur le bénéfice)."
    else:
        taux = f"{calc.ACTIVITES[activite] * 100:f}".rstrip("0").rstrip(".").replace(".", ",")
        texte = f"Chiffre d'affaires : {ca} par an. Taux : {taux} %, soit {da(r.calcule)}. Minimum annuel : {da(r.minimum)}. Impôt à payer pour l'année : {da(r.du)}, {_month(r.du)}."
        texte += (
            " Paiement en une seule fois, au plus tard le 30 juin." if r.calcule <= r.minimum
            else f" Paiement en trois fois : {da(r.tranches[0])} (50 %) au plus tard le 30 juin, {da(r.tranches[1])} (25 %) du 1er au 15 septembre, {da(r.tranches[2])} (25 %) du 1er au 15 décembre."
        )
    rules = ["ifu/taux-de-l-ifu", "ifu/minimum-d-ifu-a-payer"]
    if activite == "Auto-entrepreneur":
        rules = ["auto-entrepreneur/impot-et-plafond-de-l-auto-entrepreneur"]
    return _calcul(f"Calcul de l'impôt forfaitaire (IFU), {activite.lower()}", texte, *rules)


def impot_societe(benefice_annuel: int, activite: str) -> Ref:
    du = calc.ibs(int(benefice_annuel), activite)
    taux = int(calc.IBS[activite] * 100)
    texte = f"Bénéfice : {da(benefice_annuel)} par an. Taux : {taux} %. Impôt à payer : {da(du)}, {_month(du)}. Bénéfice restant après impôt : {da(int(benefice_annuel) - du)}."
    return _calcul(f"Calcul de l'impôt des sociétés (IBS), {activite.lower()}", texte, "regime-reel/taux-de-l-ibs", "regime-reel/payer-l-ibs-acomptes-et-minimum")


def impot_entreprise_individuelle(benefice_annuel: int) -> Ref:
    du = calc.irg(int(benefice_annuel))
    texte = f"Bénéfice au régime réel : {da(benefice_annuel)} par an. IRG calculé tranche par tranche : {da(du)}, {_month(du)}. Bénéfice restant après IRG : {da(int(benefice_annuel) - du)}."
    return _calcul("Calcul de l'IRG d'une entreprise individuelle", texte, "regime-reel/bareme-de-l-irg-pour-une-entreprise-individuelle")


def cotisation_casnos(revenu_annuel: int) -> Ref:
    assiette, du = calc.casnos(int(revenu_annuel))
    borne = "" if assiette == revenu_annuel else f" Le calcul utilise l'assiette {'minimum' if assiette > revenu_annuel else 'maximum'} de {da(assiette)}."
    texte = f"Revenu annuel déclaré : {da(revenu_annuel)}.{borne} Cotisation : 15 %, soit {da(du)} par an, {_month(du)}. Un auto-entrepreneur peut choisir à la place le forfait de 24 000 DA par an, soit 2 000 DA par mois."
    return _calcul("Calcul de la cotisation CASNOS", texte, "social/montant-de-la-cotisation-casnos", "social/quand-payer-la-casnos", "auto-entrepreneur/casnos-de-l-auto-entrepreneur")


def cout_salarie(salaire_brut_mensuel: int) -> Ref:
    brut = int(salaire_brut_mensuel)
    retenue, employeur, total = calc.salaire(brut)
    texte = f"Salaire brut : {da(brut)} par mois. Part de l'employeur (25 %) : {da(employeur)}. Coût pour l'entreprise : {da(total)} par mois, soit {da(total * 12)} par an. Part du salarié (9 %) : {da(retenue)}, il reste {da(brut - retenue)} avant l'IRG sur salaire, qui n'est pas calculé ici."
    if brut < calc.SNMG:
        texte += f" Attention : ce salaire est sous le salaire minimum de {da(calc.SNMG)}."
    return _calcul("Calcul du coût d'un salarié", texte, "social/taux-de-cotisation-cnas", "social/salaire-minimum-snmg-et-duree-du-travail")


def financement(organisme: str, cout_projet: int, situation: str = "Étudiant ou sans emploi") -> Ref:
    nesda, cout = organisme == "NESDA", int(cout_projet)
    plafond = 10_000_000 if nesda else 1_000_000
    if cout > plafond:
        texte = f"Un projet de {da(cout)} dépasse le maximum de {da(plafond)} financé par {organisme}."
    else:
        parts = calc.NESDA[situation] if nesda else calc.ANGEM
        apport, agence, banque = calc.financement(cout, parts)
        texte = f"Projet de {da(cout)}" + (f", situation : {situation.lower()}" if nesda else "")
        texte += f". Apport personnel ({parts[0]} %) : {da(apport)}. Prêt {organisme} sans intérêts ({parts[1]} %) : {da(agence)}."
        texte += f" Crédit bancaire ({parts[2]} %) : {da(banque)}." if banque else " Pas de crédit bancaire."
        texte += " Les prêts sont à rembourser."
    rules = ["financement/formules-de-financement-de-la-nesda", "financement/conditions-et-formation-nesda"] if nesda else ["financement/micro-credit-angem-pour-creer-une-activite"]
    return _calcul(f"Simulation de financement {organisme}" + (f", {situation[0].lower()}{situation[1:]}" if nesda else ""), texte, *rules)


def prix_de_vente(cout_unitaire: int, marge_pourcent: int, tva: int | str = 0) -> Ref:
    tva = int(tva)
    ht, ttc, gain = calc.prix(int(cout_unitaire), int(marge_pourcent), tva)
    texte = f"Coût d'une unité : {da(cout_unitaire)}. Marge : {int(marge_pourcent)} % du prix de vente. Prix hors taxe : {da(ht)}. Bénéfice brut par unité : {da(gain)}."
    texte += f" Avec {tva} % de TVA, prix à afficher : {da(ttc)}." if tva else " Sans TVA (à l'IFU), c'est le prix à afficher."
    return _calcul("Calcul d'un prix de vente", texte, "regime-reel/taux-de-tva")


# ---------------------------------------------------------------- liste officielle des activités

@lru_cache
def activites() -> tuple[dict, ...]:
    with open(CORPUS / "activites.tsv", encoding="utf-8", newline="") as f:
        return tuple(csv.DictReader(f, delimiter="\t"))


@lru_cache
def _activity_words() -> tuple[set, ...]:
    return tuple(set(keywords(a["fr"])) for a in activites())


@lru_cache
def _activity_vectors() -> np.ndarray:
    return np.load(CORPUS / "activites.npy").astype(np.float32) / 127


def chercher_activite(metier: str, embedder=None) -> Ref:
    wanted = set(keywords(metier))
    scores = np.array([len(wanted & words) / (len(wanted) or 1) + 0.15 * len(wanted & words) / (len(words) or 1) for words in _activity_words()])
    if any("\u0600" <= c <= "\u06ff" for c in metier):
        scores += np.array([sum(w in a["ar"] for w in metier.split() if len(w) > 2) for a in activites()])
    if embedder is not None:
        scores = scores * 0.5 + _activity_vectors() @ embedder([metier], "query")[0]
    best = [i for i in np.argsort(-scores, kind="stable")[:8] if scores[i] > 0]
    lines = [
        f"- {a['fr']} ({a['ar']}), code {a['code']}, domaine : {a['domaine']}{'' if a['disponible'] == 'oui' else ' : inscription actuellement fermée'}"
        for a in (activites()[i] for i in best)
    ]
    texte = f"Activités de la liste officielle de l'ANAE les plus proches de « {metier} » :\n" + ("\n".join(lines) or "- aucune")
    texte += "\nSi aucune ne correspond vraiment au métier demandé, l'activité n'est pas dans la liste : le statut d'auto-entrepreneur ne la couvre pas."
    return Ref(f"activites/{normalize(metier)[:60]}", "liste", f"Liste officielle des activités : {metier}", texte, (load_sources()["anae-activites"],))


# ---------------------------------------------------------------- déclaration au modèle

def _tool(name: str, description: str, required: tuple[str, ...], **properties) -> dict:
    return {"name": name, "description": description, "parameters": {"type": "object", "properties": properties, "required": list(required)}}


_DA = {"type": "integer", "description": "montant en dinars algériens (DA), pas en centimes"}
DECLARATIONS = [
    _tool("chercher", "Cherche d'autres passages dans les documents. À utiliser quand les passages fournis ne répondent pas, ou pour une question en darija.", ("requete",),
          requete={"type": "string", "description": "mots-clés précis, en français"}),
    _tool("chercher_activite", "Vérifie si un métier est dans la liste officielle des activités autorisées pour l'auto-entrepreneur.", ("metier",),
          metier={"type": "string", "description": "le métier, en français"}),
    _tool("impot_ifu", "Calcule l'impôt forfaitaire (IFU) d'un petit commerçant, d'un prestataire ou d'un auto-entrepreneur, à partir du chiffre d'affaires.", ("chiffre_affaires_annuel", "activite"),
          chiffre_affaires_annuel=_DA, activite={"type": "string", "enum": list(calc.ACTIVITES), "description": "« Auto-entrepreneur » dès que la personne a la carte ou parle de ce statut, quel que soit son métier. Sinon, vente de biens ou services."}),
    _tool("impot_societe", "Calcule l'impôt sur les bénéfices d'une société (IBS : SARL, EURL, SPA).", ("benefice_annuel", "activite"),
          benefice_annuel=_DA, activite={"type": "string", "enum": list(calc.IBS)}),
    _tool("impot_entreprise_individuelle", "Calcule l'IRG d'une entreprise individuelle au régime réel, à partir du bénéfice.", ("benefice_annuel",), benefice_annuel=_DA),
    _tool("cotisation_casnos", "Calcule la cotisation CASNOS annuelle d'un indépendant.", ("revenu_annuel",), revenu_annuel=_DA),
    _tool("cout_salarie", "Calcule ce que coûte un salarié à l'entreprise, à partir du salaire brut mensuel.", ("salaire_brut_mensuel",), salaire_brut_mensuel=_DA),
    _tool("financement", "Répartit un projet entre apport personnel, prêt de l'agence et crédit bancaire (NESDA ou ANGEM).", ("organisme", "cout_projet"),
          organisme={"type": "string", "enum": ["NESDA", "ANGEM"]}, cout_projet=_DA, situation={"type": "string", "enum": list(calc.NESDA), "description": "pour la NESDA seulement"}),
    _tool("prix_de_vente", "Calcule un prix de vente à partir du coût et de la marge voulue.", ("cout_unitaire", "marge_pourcent"),
          cout_unitaire=_DA, marge_pourcent={"type": "integer", "description": "part du prix de vente, de 1 à 90"}, tva={"type": "string", "enum": ["0", "9", "19"], "description": "taux de TVA ; 0 à l'IFU"}),
]
_CALCULS = {f.__name__: f for f in (impot_ifu, impot_societe, impot_entreprise_individuelle, cotisation_casnos, cout_salarie, financement, prix_de_vente)}


def run(name: str, args: dict, search: Search) -> list[Ref]:
    """Exécute un outil demandé par le modèle. Des arguments impossibles donnent une liste vide, jamais une erreur."""
    try:
        if name == "chercher":
            return with_exclusions([passage_ref(h.passage) for h in search(str(args["requete"]), 5)])
        if name == "chercher_activite":
            return [chercher_activite(str(args["metier"]), search.embedder)]
        if any(isinstance(v, (int, float)) and not 0 <= v <= 10**12 for v in args.values()):
            return []
        found = [_CALCULS[name](**args)]
        if name == "impot_ifu" and args["activite"] != "Auto-entrepreneur":
            found.append(passage_ref(_by_id()[EXCLUSIONS]))
        return found
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return []


def label(name: str, args: dict) -> str:
    """Ce que la personne voit pendant que l'outil travaille."""
    if name == "chercher":
        return f"Je cherche : {args.get('requete', '')}"
    if name == "chercher_activite":
        return f"Je vérifie la liste officielle des activités : {args.get('metier', '')}"
    return "Je fais le calcul"
