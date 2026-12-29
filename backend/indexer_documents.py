"""Indexation locale des PDF de knowledge_base/documents dans Qdrant."""

import argparse

from backend.app.assistant.erreurs import ErreurAssistant
from backend.app.assistant.rag.embeddings import Embeddings
from backend.app.assistant.rag.indexer import Bilan, indexer
from backend.app.assistant.rag.vector_store import IndexDocuments
from backend.app.core.config import ReglagesAssistant


def afficher(bilan: Bilan):
    for nom, etat in bilan.etats.items():
        print(f"  {nom} : {etat}")
    for nom, motif in bilan.erreurs.items():
        print(f"  {nom} : ERREUR, {motif}")
    for nom, pages in bilan.ocr.items():
        print(f"  {nom} : OCR nécessaire (non implémenté) pour les pages {pages}")
    for nom in bilan.absents:
        print(f"  {nom} : présent dans l’index mais absent du dossier")
    print(
        f"Documents lus {bilan.documents} · pages {bilan.pages} · "
        f"pages sans texte {bilan.pages_sans_texte} · chunks {bilan.chunks} · "
        f"erreurs {len(bilan.erreurs)}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recreer",
        action="store_true",
        help="supprimer et reconstruire l’index FraudShield, après un changement de modèle ou de découpage",
    )
    parser.add_argument(
        "--retirer-absents",
        action="store_true",
        help="retirer de l’index les documents qui ne sont plus dans le dossier",
    )
    args = parser.parse_args()
    reglages = ReglagesAssistant.from_env()
    index = IndexDocuments(reglages.qdrant_url, reglages.collection)
    print(f"Collection {reglages.collection} · embeddings {reglages.embedding}")
    try:
        bilan = indexer(
            reglages,
            index,
            Embeddings(reglages),
            recreer=args.recreer,
            retirer_absents=args.retirer_absents,
        )
    except ErreurAssistant as exc:
        parser.exit(1, f"{exc}\n")
    finally:
        index.fermer()
    afficher(bilan)
    if bilan.erreurs:
        parser.exit(1)


if __name__ == "__main__":
    main()
