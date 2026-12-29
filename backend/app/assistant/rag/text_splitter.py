"""Découpage en passages. Un passage reste sur une page pour que sa citation soit exacte."""

from uuid import NAMESPACE_URL, uuid5

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel

from .document_loader import DocumentLu


class Passage(BaseModel):
    """Contenu et provenance enregistrés dans Qdrant."""

    id: str
    fichier: str
    empreinte: str
    page: int
    position: int
    ecriture: str
    texte: str
    titre: str | None = None
    organisme: str | None = None
    date: str | None = None
    origine: str | None = None
    droits: str | None = None


def decouper(document: DocumentLu, taille: int, chevauchement: int) -> list[Passage]:
    # Couper d'abord aux lignes, puis aux phrases, puis aux mots.
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=taille,
        chunk_overlap=chevauchement,
        separators=["\n", ". ", " ", ""],
        keep_separator="end",
    )
    passages = []
    for page in document.pages:
        for i, texte in enumerate(splitter.split_text(page.texte)):
            # Même document, même page, même position : même identifiant.
            cle = (
                f"fraudshield/{document.fichier}/{document.empreinte}/{page.numero}/{i}"
            )
            passages.append(
                Passage(
                    id=str(uuid5(NAMESPACE_URL, cle)),
                    fichier=document.fichier,
                    empreinte=document.empreinte,
                    page=page.numero,
                    position=i,
                    ecriture=page.ecriture,
                    texte=texte,
                    **document.fiche,
                )
            )
    return passages
