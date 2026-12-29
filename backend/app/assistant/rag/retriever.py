"""Recherche des passages proches d'une question."""

from ...core.config import ReglagesAssistant
from .document_loader import Page
from .embeddings import Embeddings
from .text_splitter import Passage
from .vector_store import IndexDocuments


class Recherche:
    """Ouverte une fois par application. Les connexions sont établies à l'usage."""

    def __init__(
        self,
        reglages: ReglagesAssistant,
        index: IndexDocuments | None = None,
        embeddings: Embeddings | None = None,
    ):
        self.reglages = reglages
        self.index = index or IndexDocuments(reglages.qdrant_url, reglages.collection)
        self.embeddings = embeddings or Embeddings(reglages)

    def verifier(self):
        self.index.verifier(self.embeddings.modele)

    def passages(self, question: str) -> list[tuple[Passage, float]]:
        """Au plus RAG_PASSAGES résultats au-dessus du score minimal.

        Le score mesure une proximité de sens, pas la présence de la réponse. Le
        prompt demande donc aussi au LLM de s'abstenir si les passages ne suffisent pas.
        """
        self.verifier()
        # Un guide contient ses versions française et arabe : ne pas citer les deux.
        ecriture = Page(0, question).ecriture
        return self.index.rechercher(
            self.embeddings.question(question),
            self.reglages.passages,
            self.reglages.score_min,
            ecriture,
        )
