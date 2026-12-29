"""Relie l'API au graphe de l'assistant."""

from fastapi import HTTPException
from langsmith import tracing_context
from starlette.datastructures import State

from ..assistant.controles import masquer_cartes
from ..assistant.erreurs import ErreurAssistant, ErreurOutil
from ..assistant.graph import GRAPHE, Contexte
from ..assistant.mcp.client import ClientOutils
from ..assistant.mcp.server import creer_serveur
from ..assistant.modeles import creer_llm, etat_ollama
from ..schemas.assistant import EtatAssistant, Question, ReponseAssistant, Source

EXTRAIT = 400


def etat(state: State) -> EtatAssistant:
    reglages = state.settings.assistant
    ollama = etat_ollama(reglages)
    if not ollama.llm:
        message = (
            f"Assistant indisponible. Modèle absent, exécutez : ollama pull {reglages.llm}"
            if ollama.accessible
            else "Assistant indisponible. Ollama ne répond pas sur cette machine."
        )
        return EtatAssistant(disponible=False, message=message, modele=reglages.llm)
    probleme = None
    if not ollama.embedding:
        probleme = f"Modèle absent, exécutez : ollama pull {reglages.embedding}"
    else:
        try:
            state.recherche.verifier()
        except ErreurAssistant as exc:
            probleme = str(exc)
    return EtatAssistant(
        disponible=True,
        documents=probleme is None,
        modele=reglages.llm,
        message=f"Recherche documentaire indisponible. {probleme}"
        if probleme
        else "Données FraudShield et documents disponibles.",
    )


def repondre(state: State, jeton: str, corps: Question) -> ReponseAssistant:
    reglages = state.settings.assistant
    contexte = Contexte(
        llm=creer_llm(reglages),
        # Serveur MCP propre à cette question, limité à la session de l'analyste.
        outils=ClientOutils(creer_serveur(state, lambda _: jeton)),
        appel_natif=etat_ollama(reglages).outils,
    )
    entree = {
        "question": masquer_cartes(corps.question),
        "precedentes": [masquer_cartes(q) for q in corps.precedentes],
    }
    try:
        # Aucun envoi vers LangSmith, même si l'environnement l'active.
        with tracing_context(enabled=False):
            fin = GRAPHE.invoke(entree, context=contexte)
    except ErreurOutil as exc:
        # Le graphe ne laisse sortir que le refus de session.
        raise HTTPException(401, str(exc)) from None
    except ErreurAssistant as exc:
        raise HTTPException(503, str(exc)) from None
    return ReponseAssistant(
        type=fin["type"],
        reponse=fin["reponse"],
        donnees=fin["donnees"],
        sources=[
            Source(
                numero=i,
                extrait=p["texte"][:EXTRAIT]
                + ("…" if len(p["texte"]) > EXTRAIT else ""),
                citee=i in fin["citees"],
                **{k: v for k, v in p.items() if k != "texte"},
            )
            for i, p in enumerate(fin["passages"], 1)
        ],
        limites=fin["limites"],
        modele=reglages.llm,
    )
