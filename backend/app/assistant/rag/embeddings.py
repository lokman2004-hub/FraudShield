"""Vecteurs calculés par Ollama. Documents et questions passent par le même modèle."""

import httpx
from langchain_ollama import OllamaEmbeddings
from ollama import ResponseError

from ...core.config import ReglagesAssistant
from ..erreurs import ServiceIndisponible

# Certains modèles ont été entraînés avec un préfixe distinct par usage.
PREFIXES = {"nomic-embed-text": ("search_document: ", "search_query: ")}
LOT = 32


class Embeddings:
    def __init__(self, reglages: ReglagesAssistant):
        self.modele = reglages.embedding.removesuffix(":latest")
        self._prefixes = PREFIXES.get(self.modele.split(":")[0], ("", ""))
        self._ollama = OllamaEmbeddings(
            model=reglages.embedding,
            base_url=reglages.ollama_url,
            client_kwargs={"timeout": reglages.delai_llm, "trust_env": False},
        )

    def _calculer(self, textes: list[str]) -> list[list[float]]:
        try:
            return self._ollama.embed_documents(textes)
        except ResponseError:
            raise ServiceIndisponible(
                f"Modèle d’embedding indisponible. Exécutez : ollama pull {self.modele}"
            ) from None
        except (ConnectionError, httpx.HTTPError):
            raise ServiceIndisponible(
                "Ollama ne répond pas. Ouvrez l’application Ollama puis réessayez."
            ) from None

    def documents(self, textes: list[str]) -> list[list[float]]:
        vecteurs = []
        for i in range(0, len(textes), LOT):
            vecteurs += self._calculer(
                [self._prefixes[0] + t for t in textes[i : i + LOT]]
            )
        return vecteurs

    def question(self, texte: str) -> list[float]:
        return self._calculer([self._prefixes[1] + texte])[0]
