"""Lecture des fiches et du registre des sources."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"


@dataclass(frozen=True)
class Source:
    id: str
    organisme: str
    titre: str
    url: str
    officiel: bool
    page: date | None  # date de mise à jour affichée par la page, si elle existe


@dataclass(frozen=True)
class Passage:
    id: str  # par exemple « ifu/taux-de-l-ifu »
    fiche: str
    theme: str
    titre: str
    texte: str
    sources: tuple[Source, ...]

    @property
    def contenu(self) -> str:
        return f"{self.fiche}. {self.titre}\n{self.texte}"


@dataclass(frozen=True)
class Site:
    nom: str
    url: str
    usage: str


@lru_cache
def load_sites() -> tuple[Site, ...]:
    """Annuaire des sites officiels : les seuls liens que l'assistant peut donner, avec ceux des sources."""
    return tuple(Site(**s) for s in yaml.safe_load((CORPUS / "sites.yaml").read_text(encoding="utf-8")))


def _slug(text: str) -> str:
    from .text import normalize

    return re.sub(r"[^a-z0-9]+", "-", normalize(text)).strip("-")


@lru_cache
def consulted_on() -> date:
    return yaml.safe_load((CORPUS / "sources.yaml").read_text(encoding="utf-8"))["consulte"]


@lru_cache
def load_sources() -> dict[str, Source]:
    raw = yaml.safe_load((CORPUS / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    return {
        key: Source(key, s["organisme"], s["titre"], s["url"], bool(s["officiel"]), s.get("page"))
        for key, s in raw.items()
    }


@lru_cache
def load_passages() -> tuple[Passage, ...]:
    """Chaque section « ## » d'une fiche devient un passage : une idée, ses chiffres, ses sources."""
    sources = load_sources()
    passages = []
    for path in sorted((CORPUS / "fiches").glob("*.md")):
        _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
        meta = yaml.safe_load(head)
        for block in re.split(r"^## ", body, flags=re.M)[1:]:
            titre, rest = block.split("\n", 1)
            texte, _, refs = rest.rpartition("Sources :")
            ids = [ref.strip() for ref in refs.split(",") if ref.strip()]
            if not texte.strip() or not ids:
                raise ValueError(f"{path.name} : la section « {titre} » n'a pas de texte ou pas de source")
            missing = [i for i in ids if i not in sources]
            if missing:
                raise ValueError(f"{path.name} : source inconnue {missing} dans « {titre} »")
            passages.append(
                Passage(
                    id=f"{path.stem}/{_slug(titre)}",
                    fiche=meta["titre"],
                    theme=meta["theme"],
                    titre=titre.strip(),
                    texte=texte.strip(),
                    sources=tuple(sources[i] for i in ids),
                )
            )
    return tuple(passages)
