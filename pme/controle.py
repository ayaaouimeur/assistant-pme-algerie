"""Contrôle d'une réponse, ligne par ligne, avant de l'afficher.

Une phrase est retirée si elle contient un nombre qui ne figure dans aucune preuve, ou un lien absent de l'annuaire.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import unquote, urlsplit

from .corpus import Source, load_sites, load_sources
from .text import claims, numbers

CITE = re.compile(r"\s*\[(?:passages?\s*)?(\d+(?:\s*[,;et]+\s*\d+)*)\](?!\()")
LINK = re.compile(r"\[([^\]\n]+)\]\((\S+?)(?:\s+\"[^\"]*\")?\)")
URL = re.compile(r"https?://[^\s)\]»\"<>]+")
DOMAIN = re.compile(r"(?<![\w@/.-])(?:www\.)?(?:[a-z0-9-]+\.)+(?:dz|com|org|net|gov|fr|io|info|biz|app|online|site|website|shop|xyz|eu|ma|tn|co)(?:/[\w./%-]*\w)?(?![\w@])", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


@dataclass(frozen=True)
class Ref:
    """Une preuve numérotée : passage d'une fiche, calcul ou liste officielle."""

    id: str
    kind: str  # "passage", "calcul" ou "liste"
    titre: str
    texte: str
    sources: tuple[Source, ...]


def _key(url: str) -> str:
    parts = urlsplit(url if "//" in url else f"https://{url}")
    return parts.netloc.lower().removeprefix("www.") + unquote(parts.path).rstrip("/")


@lru_cache
def allowed() -> dict[str, str]:
    """Adresse simplifiée → adresse complète, pour l'annuaire et les sources. Un domaine seul mène à sa page d'accueil."""
    known: dict[str, str] = {}
    for url in [s.url for s in load_sites()] + [s.url for s in load_sources().values()]:
        known.setdefault(_key(url), url)
    for site in load_sites():
        known.setdefault(_key(site.url).split("/")[0], site.url)
    return known


def _links(sentence: str, evidence: str) -> str | None:
    """Vérifie les liens et rend cliquables les adresses connues. None si une adresse est inconnue."""
    known, kept = allowed(), []

    def keep(label: str, url: str) -> str:
        kept.append(f"[{label}]({url})")
        return f"\x00{len(kept) - 1}\x00"

    for pattern in (LINK, URL, DOMAIN):
        for match in list(pattern.finditer(sentence)):
            raw = match.group(2) if pattern is LINK else match.group().rstrip(".,;:")
            url = known.get(_key(raw))
            if not url:
                if pattern is DOMAIN and raw.lower() in evidence.lower():
                    continue  # par exemple « .com.dz » cité par la loi
                return None
            label = match.group(1).rstrip("/") if pattern is LINK else re.sub(r"^https?://(?:www\.)?|/$", "", raw)
            if URL.fullmatch(label.strip()):
                label = re.sub(r"^https?://(?:www\.)?|/$", "", label.strip())
            # Un libellé qui ressemble à une adresse doit être la vraie : « impots.gov.dz » ne peut pas mener à mfdgi.gov.dz.
            shown = DOMAIN.fullmatch(label.strip())
            if shown and _key(shown.group()).split("/")[0] != _key(url).split("/")[0]:
                label = _key(url).split("/")[0]
            sentence = sentence.replace(match.group() if pattern is LINK else raw, keep(label, url), 1)
    if any(mail not in evidence for mail in EMAIL.findall(sentence)):
        return None
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], sentence)


def _cited(text: str) -> list[int]:
    return [int(n) for group in CITE.findall(text) for n in re.findall(r"\d+", group)]


def check_line(line: str, refs: list[Ref], known: str = "") -> tuple[str, list[int], list[str]]:
    """Renvoie la ligne gardée, les numéros des preuves citées et les phrases retirées.

    known : ce que la conversation a déjà établi (messages de la personne, réponses déjà contrôlées).
    """
    line = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line.rstrip())
    prefix = re.match(r"\s*(?:#{1,6}\s+|(?:[-*•]|\d{1,2}[.)])\s+)?", line).group()
    body = line[len(prefix):]
    if not body.strip():
        return "", [], []
    prefix = "" if "#" in prefix else prefix.replace("•", "-")
    # « … 12 %. [2] » devient « … 12 % [2]. » : la citation reste avec sa phrase.
    body = re.sub(r"([.!?؟:])((?:\s*\[\d[\d\s,;]*\](?!\())+)", lambda m: m.group(2) + m.group(1), body)
    in_line = [n for n in dict.fromkeys(_cited(body)) if 1 <= n <= len(refs)]
    line_evidence = numbers("\n".join(refs[n - 1].texte for n in in_line))
    base = numbers(known)
    everything = known + "\n" + "\n".join(r.texte for r in refs)
    kept: list[tuple[str, tuple[int, ...]]] = []
    used, dropped = [], []
    for sentence in re.split(r"(?<=[.!?؟])\s+(?=[^\s\d%.,;)])", body):
        own = [n for n in dict.fromkeys(_cited(sentence)) if 1 <= n <= len(refs)]
        text = re.sub(r"\s*,(?=\s*(?:[,.;:!?]|$))", "", CITE.sub("", sentence))  # « [1], [2]. » laisserait une virgule seule
        missing = claims(re.sub(DOMAIN, " ", re.sub(URL, " ", LINK.sub(r"\1", text)))) - line_evidence - base
        if missing:
            proof = next((i for i, r in enumerate(refs, 1) if missing <= numbers(r.texte)), None)
            if proof is None:
                dropped.append(sentence)
                continue
            own.append(proof)
        text = _links(text, everything)
        if text is None:
            dropped.append(sentence)
            continue
        if text.strip():
            kept.append((re.sub(r"\s+([.,])$", r"\1", text.strip()), tuple(dict.fromkeys(own))))
            used += own
    # La pastille suit la phrase. Si la phrase suivante a la même preuve, une seule pastille suffit.
    joined = " ".join(
        text + (" " + "".join(f"[{n}]" for n in own) if own and (i + 1 == len(kept) or kept[i + 1][1] != own) else "")
        for i, (text, own) in enumerate(kept)
    )
    # Une phrase retirée peut laisser un gras ouvert.
    if joined.count("**") % 2:
        joined = joined.replace("**", "")
    return (prefix + joined if joined else ""), list(dict.fromkeys(used)), dropped
