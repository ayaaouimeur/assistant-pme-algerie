"""Outils de texte : normalisation, mots-clés et lecture des nombres."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

STOPWORDS = set(
    "a ai au aux avec c ce ces cette comment d dans de des du elle en est et eu il ils j je l la le les leur lui ma mais "
    "me mes mon n ne nous on ou par pas plus pour qu que quel quelle quelles quels qui quoi s sa se ses si son sont sur t "
    "ta te tes toi ton tu un une vous y dois doit doivent faut faire fait peut peux puis veux etre avoir combien quand "
    "algerie algerien algerienne the of to in is what how do i my for and".split()
)

# Anciens noms et mots courants, reliés aux termes utilisés dans les fiches.
SYNONYMS = {
    "ansej": "nesda anade",
    "anade": "nesda",
    "andi": "aapi",
    "smic": "snmg salaire minimum",
    "patente": "registre commerce",
    "rc": "registre commerce",
    "sas": "spas",
    "boite": "entreprise societe",
    "taxe": "impot",
    "embaucher": "salarie cnas",
    "recruter": "salarie cnas",
    "freelance": "auto-entrepreneur",
    "independant": "auto-entrepreneur casnos",
    "subvention": "financement pret",
    "credit": "financement pret bancaire",
    "retraite": "casnos cotisation",
    "startup": "start-up label",
    "com": "communication publicite",
    "pub": "publicite communication",
    "forfait": "ifu forfaitaire",
    "com": "communication publicite",
    "pub": "publicite communication",
    "liquide": "especes",
    "cash": "especes",
    "patron": "employeur gerant",
    "chomage": "sans emploi",
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower().replace("’", "'").replace("œ", "oe"))
    return "".join(c for c in text if not unicodedata.combining(c))


_ENGLISH = set("the is are what how do does can my for much when where which who should need have i to of and in from long it get".split())
_FRENCH = set("le la les l de des du d un une est je j mon ma mes pour quel quelle que qu combien comment il et en dans sur ai".split())


def language(text: str) -> str:
    """Langue de la question : arabe, anglais ou français (par défaut)."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum("\u0600" <= c <= "\u06ff" for c in letters) > len(letters) / 3:
        return "ar"
    words = re.findall(r"[a-z]+", normalize(text))
    return "en" if sum(w in _ENGLISH for w in words) > sum(w in _FRENCH for w in words) else "fr"


def _stem(word: str) -> str:
    if len(word) <= 4 or word.isdigit():
        return word
    for suffix in ("ations", "ation", "ements", "ement", "iques", "ique", "ees", "ers", "ee", "er", "es", "s", "x", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def keywords(text: str, expand: bool = False) -> list[str]:
    """Mots utiles à la recherche. « 8 000 000 » devient un seul mot."""
    text = re.sub(r"(?<=\d)[\s.\u00a0\u202f](?=\d{3}\b)", "", normalize(text))
    words = re.findall(r"[a-z0-9]+(?:-[a-z]+)*", text)
    if expand:
        words += [w for word in words for w in SYNONYMS.get(word, "").split()]
    return [_stem(w) for w in words if w not in STOPWORDS and (len(w) > 1 or w.isdigit())]


_WORDS = {
    "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "quinze": 15, "vingt": 20, "trente": 30, "cinquante": 50,
    "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
}
_SCALE = {"mille": 10**3, "k": 10**3, "kda": 10**3, "thousand": 10**3, "ألف": 10**3, "آلاف": 10**3, "m": 10**6, "million": 10**6, "millions": 10**6, "milliard": 10**9, "milliards": 10**9, "billion": 10**9, "مليون": 10**6, "ملايين": 10**6, "مليار": 10**9}
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_NUMBER = re.compile(r"\d{1,3}(?:[ \u00a0\u202f.,]\d{3})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def numbers(text: str) -> set[Decimal]:
    """Tous les nombres d'un texte, quelle que soit leur écriture : 8 000 000, 8 millions, trois, 0,5."""
    text = text.translate(_ARABIC_DIGITS)
    found = set()
    for match in _NUMBER.finditer(text):
        raw = re.sub(r"[ \u00a0\u202f]", "", match.group())
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
            raw = re.sub(r"[.,]", "", raw)
        value = Decimal(raw.replace(",", "."))
        after = re.match(r"[\s\u00a0\u202f]*(\w+)", text[match.end():])
        scale = _SCALE.get(after.group(1).lower(), 1) if after else 1
        found.add(value * scale)
        if after and after.group(1).lower() in ("m", "k"):
            found.add(value)  # « 12 m » peut aussi être une longueur
    for word in re.findall(r"[a-z]+", normalize(text)):
        if word in _WORDS:
            found.add(Decimal(_WORDS[word]))
    return {n.normalize() for n in found}


_AMOUNT = re.compile(
    rf"(?P<nombre>{_NUMBER.pattern})[ \u00a0\u202f]*(?P<echelle>milliards?|millions?|mille|ملايين|مليون|ألف|آلاف|[mk]\b)?[ \u00a0\u202f]*"
    r"(?:de[ \u00a0]+|d['’])?(?P<centimes>centimes?|cts\b|سنتيم)?", re.I)
_MONTHLY = re.compile(r"par mois|/ ?mois|mensuel|chaque mois|au mois|per month|a month|monthly|f(?:el|i|f)? ?(?:ch|sh)har|شهر", re.I)


def amounts(text: str) -> list[str]:
    """Conversions sûres, faites ici plutôt que par le modèle : centimes en dinars, et par mois en par an."""
    text = text.translate(_ARABIC_DIGITS)
    found, matches = [], list(_AMOUNT.finditer(text))
    for i, match in enumerate(matches):
        value = max(numbers(match.group("nombre")), default=Decimal(0)) * _SCALE.get((match.group("echelle") or "").lower(), 1)
        cents, end = match.group("centimes"), matches[i + 1].start() if i + 1 < len(matches) else len(text)
        monthly = _MONTHLY.search(re.split(r"[.!?؟\n]", text[match.end():end][:40])[0])
        # « 2 millions » sans unité : beaucoup d'Algériens pensent en centimes. Les deux lectures sont données.
        unclear = not cents and re.match("million|مليون|ملايين", (match.group("echelle") or "").lower()) and not re.match(r"\s*(?:de\s+)?(?:da\b|dzd|dinar|دينار|دج)", text[match.end():], re.I)
        if value < 1000 or not (cents or monthly or unclear):
            continue
        dinars = value / 100 if cents else value
        line = f"« {match.group().strip()} » = {da(dinars)}" + (f" par mois, soit {da(dinars * 12)} par an" if monthly else "")
        if unclear:
            line += f" ; si la personne compte en centimes : {da(value / 100)}" + (f" par mois, soit {da(value * 12 / 100)} par an" if monthly else "")
        if line not in found:
            found.append(line)
    return found


def da(value) -> str:
    return f"{int(value):,} DA".replace(",", " ")


_UNIT = (
    r"(?:%|da\b|dinars?|millions?|milliards?|mille|jours?|jrs|semaines?|mois|ans?\b|annees?|heures?|fois|associes?|actionnaires?|salaries?|"
    r"employes?|exemplaires?|tranches?|noms?|classes?|days?|weeks?|months?|years?|hours?|times|partners?|shareholders?|employees?)"
)
_HARMLESS = re.compile(
    r"\s*(?:grandes?\s+|petites?\s+|principales?\s+|main\s+)?(?:etapes?|options?|possibilites?|choix|solutions?|points?|questions?|facons?|manieres?|"
    r"conseils?|idees?|choses?|pistes?|cas\b|criteres?|conditions?|situations?|formules?|steps?|ways?|tips?|ideas?|things?|خطوات|خيارات|شروط|أسئلة)"
)


def claims(text: str) -> set[Decimal]:
    """Nombres qui affirment quelque chose. « 3 étapes » ou « 1. » au début d'une liste n'ont pas besoin de preuve."""
    text = re.sub(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+", "", text.translate(_ARABIC_DIGITS))
    kept = set()
    for match in _NUMBER.finditer(text):
        if re.fullmatch(r"\d{1,2}", match.group()) and _HARMLESS.match(normalize(text[match.end():])):
            continue
        kept |= _first(text[match.start():])
    flat = normalize(text)
    for word, value in _WORDS.items():
        if re.search(rf"\b{word}\b\s*{_UNIT}", flat):
            kept.add(Decimal(value).normalize())
    return {n for n in kept if n > 1 or n != n.to_integral_value()}


def _first(text: str) -> set[Decimal]:
    """Le premier nombre d'un texte, avec son échelle."""
    match = _NUMBER.match(text)
    after = re.match(r"[\s\u00a0\u202f]*(\w+)", text[match.end():])
    end = match.end() + (after.end() if after and after.group(1).lower() in _SCALE and after.group(1).lower() not in ("m", "k") else 0)
    return {n for n in numbers(text[:end])}
