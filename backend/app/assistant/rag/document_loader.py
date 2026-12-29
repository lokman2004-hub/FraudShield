"""Lecture des PDF page par page et nettoyage prudent du texte."""

import hashlib
import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from ..erreurs import DocumentInvalide

ARABE = re.compile(r"[\u0600-\u06ff]")
# Ligatures latines et formes arabes de présentation, sans toucher aux exposants.
FORMES = re.compile(r"[\ufb00-\ufdff\ufe70-\ufefc]")
FICHE = ("titre", "organisme", "date", "origine", "droits")


@dataclass(frozen=True)
class Page:
    numero: int  # Position dans le PDF, à partir de 1. Peut différer du folio imprimé.
    texte: str

    @property
    def ecriture(self) -> str:
        lettres = sum(c.isalpha() for c in self.texte)
        return "arabe" if 2 * len(ARABE.findall(self.texte)) > lettres else "latine"


@dataclass(frozen=True)
class DocumentLu:
    fichier: str  # Identifiant stable du document.
    empreinte: str  # SHA-256 du PDF et de sa fiche, pour repérer une modification.
    fiche: dict[str, str]
    pages: list[Page]
    nombre_pages: int
    sans_texte: list[int] = field(default_factory=list)
    a_ocr: list[int] = field(default_factory=list)


def nettoyer(texte: str) -> str:
    texte = FORMES.sub(lambda m: unicodedata.normalize("NFKC", m[0]), texte)
    texte = re.sub(r"\u00ad\n?", "", texte)  # césure facultative
    texte = re.sub(r"[\ue000-\uf8ff]", "•", texte)  # puces des polices de symboles
    texte = re.sub(r"[^\S\n]|[\x00-\x08\x0e-\x1f\ufffd]", " ", texte)
    texte = re.sub(r"[.\u2026]{4,}", " ", texte)  # points de conduite des sommaires
    texte = re.sub(r"•\s*", "• ", texte)
    # Un tiret final peut appartenir au mot : il est conservé, seule la ligne est jointe.
    texte = re.sub(r"(?<=\w-)\n(?=\w)", "", texte)
    # Joindre les lignes d'un même paragraphe, garder les puces et les fins de phrase.
    texte = re.sub(r"(?<![.:;!?\n])[ ]*\n(?![\n•])", " ", texte)
    texte = re.sub(r" {2,}", " ", texte)
    texte = re.sub(r" ?\n ?", "\n", texte)
    return re.sub(r"\n{2,}", "\n", texte).strip()


def lire_fiches(dossier: Path) -> dict[str, dict[str, str]]:
    """Métadonnées renseignées à la main dans sources.toml, à côté du dossier."""
    chemin = dossier.parent / "sources.toml"
    if not chemin.exists():
        return {}
    fiches = tomllib.loads(chemin.read_text(encoding="utf-8"))
    return {
        nom: {k: str(v) for k, v in f.items() if k in FICHE}
        for nom, f in fiches.items()
    }


def lire_pdf(chemin: Path, fiche: dict[str, str] | None = None) -> DocumentLu:
    data = chemin.read_bytes()
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise DocumentInvalide("PDF protégé par un mot de passe.")
            pages = [Page(i, nettoyer(p.get_text())) for i, p in enumerate(pdf, 1)]
            images = {i for i, p in enumerate(pdf, 1) if p.get_images()}
    except (
        RuntimeError,
        ValueError,
    ) as exc:  # MuPDF dérive ses erreurs de RuntimeError.
        raise DocumentInvalide("PDF illisible ou endommagé.") from exc
    if not pages:
        raise DocumentInvalide("PDF sans page.")
    fiche = fiche or {}
    vides = [p.numero for p in pages if not p.texte]
    return DocumentLu(
        fichier=chemin.name,
        empreinte=hashlib.sha256(
            data + repr(sorted(fiche.items())).encode()
        ).hexdigest(),
        fiche=fiche,
        pages=[p for p in pages if p.texte],
        nombre_pages=len(pages),
        sans_texte=vides,
        a_ocr=[n for n in vides if n in images],
    )
