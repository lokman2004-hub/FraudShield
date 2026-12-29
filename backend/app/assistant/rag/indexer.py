"""Indexation reproductible : seuls les documents nouveaux ou modifiés sont recalculés."""

from dataclasses import dataclass, field
from pathlib import Path

from ...core.config import ReglagesAssistant
from ..erreurs import DocumentInvalide
from .document_loader import lire_fiches, lire_pdf
from .embeddings import Embeddings
from .text_splitter import decouper
from .vector_store import IndexDocuments

# À incrémenter si l'extraction ou le découpage change : l'ancien index sera refusé.
FORMAT = 1


@dataclass
class Bilan:
    documents: int = 0
    pages: int = 0
    pages_sans_texte: int = 0
    chunks: int = 0
    etats: dict[str, str] = field(default_factory=dict)
    ocr: dict[str, list[int]] = field(default_factory=dict)
    erreurs: dict[str, str] = field(default_factory=dict)
    absents: list[str] = field(default_factory=list)


def indexer(
    reglages: ReglagesAssistant,
    index: IndexDocuments,
    embeddings: Embeddings,
    *,
    dossier: Path | None = None,
    recreer: bool = False,
    retirer_absents: bool = False,
) -> Bilan:
    dossier = dossier or reglages.documents
    bilan = Bilan()
    fiches = lire_fiches(dossier)
    fichiers = sorted(p for p in dossier.glob("*") if p.suffix.lower() == ".pdf")

    # Vérifier Ollama avant de toucher à une collection existante.
    dimension = len(embeddings.question("vérification"))
    index.preparer(
        {
            "format": FORMAT,
            "embedding": embeddings.modele,
            "dimension": dimension,
            "chunk_taille": reglages.chunk_taille,
            "chunk_chevauchement": reglages.chunk_chevauchement,
        },
        recreer=recreer,
    )
    connus = index.contenu()

    for chemin in fichiers:
        nom = chemin.name
        try:
            document = lire_pdf(chemin, fiches.get(nom))
        except (DocumentInvalide, OSError) as exc:
            bilan.erreurs[nom] = (
                str(exc) if isinstance(exc, DocumentInvalide) else "Fichier illisible."
            )
            continue
        bilan.documents += 1
        bilan.pages += document.nombre_pages
        bilan.pages_sans_texte += len(document.sans_texte)
        if document.a_ocr:
            bilan.ocr[nom] = document.a_ocr
        passages = decouper(
            document, reglages.chunk_taille, reglages.chunk_chevauchement
        )
        bilan.chunks += len(passages)
        if not passages:
            bilan.erreurs[nom] = "Aucun texte extractible. Un OCR serait nécessaire."
            continue
        anciens = connus.get(nom)
        # Un nombre exact de passages écarte aussi une indexation interrompue.
        if anciens == {document.empreinte: len(passages)}:
            bilan.etats[nom] = "inchangé"
            continue
        index.enregistrer(passages, embeddings.documents([p.texte for p in passages]))
        if not anciens:
            bilan.etats[nom] = "ajouté"
        elif document.empreinte in anciens:
            bilan.etats[nom] = "complété"
        else:
            bilan.etats[nom] = "modifié, ancienne version remplacée"

    bilan.absents = sorted(connus.keys() - {p.name for p in fichiers})
    if retirer_absents:
        for nom in bilan.absents:
            index.retirer(nom)
    return bilan
