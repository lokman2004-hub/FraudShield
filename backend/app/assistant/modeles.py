"""LLM local servi par Ollama : création et vérification de disponibilité."""

from dataclasses import dataclass

import httpx
from langchain_ollama import ChatOllama

from ..core.config import ReglagesAssistant


@dataclass(frozen=True)
class EtatOllama:
    accessible: bool
    llm: bool = False
    outils: bool = False
    embedding: bool = False


def creer_llm(reglages: ReglagesAssistant) -> ChatOllama:
    return ChatOllama(
        model=reglages.llm,
        base_url=reglages.ollama_url,
        temperature=0,
        seed=7,
        num_ctx=reglages.contexte_llm,
        num_predict=reglages.reponse_max,
        reasoning=False,  # Réponse directe, sans raisonnement affiché ni délai associé.
        keep_alive="10m",
        client_kwargs={"timeout": reglages.delai_llm, "trust_env": False},
    )


def etat_ollama(reglages: ReglagesAssistant) -> EtatOllama:
    """Lire les capacités déclarées par Ollama, sans charger de modèle en mémoire."""
    try:
        with httpx.Client(
            base_url=reglages.ollama_url, timeout=3, trust_env=False
        ) as client:
            llm = client.post("/api/show", json={"model": reglages.llm})
            embedding = client.post("/api/show", json={"model": reglages.embedding})
            capacites = llm.json().get("capabilities", []) if llm.is_success else []
    except (httpx.HTTPError, ValueError):
        return EtatOllama(accessible=False)
    return EtatOllama(
        accessible=True,
        llm=llm.is_success,
        outils="tools" in capacites,
        embedding=embedding.is_success,
    )
