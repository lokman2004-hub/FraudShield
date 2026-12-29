"""Parcours LangGraph d'une question.

routeur ─┬─ donnees ─┬──────────────┐
         │           └─ documents ──┤
         ├─ documents ──────────────┤
         │                          ├─ redaction ─ controle ─ fin
         └─ clarification ─ fin
"""

import logging
from dataclasses import dataclass
from typing import Any, TypedDict

import httpx
from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from ollama import ResponseError

from . import prompts, router
from .controles import (
    controler_citations,
    masquer_cartes,
    nettoyer_donnees,
    nombres_non_fournis,
    retirer_liens,
)
from .erreurs import ServiceIndisponible
from .mcp.client import Appel, ClientOutils

log = logging.getLogger(__name__)
ABSENTE = "INFORMATION_ABSENTE"
PANNES = (ResponseError, httpx.HTTPError, ConnectionError)

AIDE = (
    "Je peux consulter les données FraudShield (statistiques, import, transaction, alerte, "
    "explication XAI) et chercher dans les documents sur la carte bancaire et la fraude. "
    "Reformulez votre question dans ce cadre, par exemple « Combien d’alertes ont été "
    "déclenchées par le LSTM ? »."
)
SANS_NUMERO = (
    "Précisez le numéro de l’alerte ou de la transaction, par exemple « Explique l’alerte "
    "17 ». Les numéros figurent dans la page Alertes et XAI."
)
SANS_PASSAGE = (
    "Aucun passage suffisamment proche de la question dans les documents indexés."
)
SANS_REPONSE = (
    "Je n’ai pas trouvé cette information dans les documents indexés. Je préfère ne pas "
    "répondre sans source."
)
RAPPEL_ALERTE = "Une alerte est une transaction à examiner, pas une fraude confirmée. Les scores ne sont pas des probabilités de fraude."


@dataclass(frozen=True)
class Contexte:
    """Services liés à la question en cours. Ils ne font pas partie de l'état du graphe."""

    llm: BaseChatModel
    outils: ClientOutils
    appel_natif: bool = True


class Etat(TypedDict, total=False):
    question: str
    precedentes: list[str]
    appels: list[Appel]
    numero_manquant: bool
    type: str
    donnees: list[dict[str, Any]]
    passages: list[dict[str, Any]]
    messages: list[str]  # Échecs d'outils et absences, affichables.
    reponse: str
    citees: set[int]
    limites: list[str]


def routeur(etat: Etat, runtime: Runtime[Contexte]) -> Etat:
    ctx = runtime.context
    question, precedentes = etat["question"], etat["precedentes"]
    outils = ctx.outils.lister()
    limites = []
    try:
        if not ctx.appel_natif:
            raise ValueError
        appels = router.proposer(ctx.llm, outils, question, precedentes)
        # Le modèle oublie parfois de chercher. Les documents restent la seule source.
        appels = appels or router.regles(question, precedentes)
    except (*PANNES, ValueError):
        appels = router.regles(question, precedentes)
        limites.append("Outils choisis par mots-clés, sans le modèle de langage.")
    appels, manque = router.valider(appels, outils, question, precedentes)
    return {
        "appels": appels,
        "numero_manquant": manque,
        "type": router.categorie(appels),
        "donnees": [],
        "passages": [],
        "messages": [],
        "citees": set(),
        "limites": limites,
    }


def _appeler(etat: Etat, ctx: Contexte, appels: list[Appel]):
    """Exécuter des outils MCP. Une session refusée interrompt toute la question."""
    reussis, messages = [], list(etat["messages"])
    for r in ctx.outils.appeler(appels):
        if r.erreur and r.erreur.code == "session":
            raise r.erreur
        if r.erreur:
            messages.append(str(r.erreur))
        else:
            reussis.append(r)
    return reussis, messages


def donnees(etat: Etat, runtime: Runtime[Contexte]) -> Etat:
    appels = [a for a in etat["appels"] if a.outil != router.DOCUMENTS]
    reussis, messages = _appeler(etat, runtime.context, appels)
    if etat["numero_manquant"]:
        messages.append(SANS_NUMERO)
    return {
        "donnees": [
            {
                "outil": r.appel.outil,
                "parametres": r.appel.arguments,
                "resultat": nettoyer_donnees(r.donnees),
            }
            for r in reussis
        ],
        "messages": messages,
    }


def documents(etat: Etat, runtime: Runtime[Contexte]) -> Etat:
    appels = [a for a in etat["appels"] if a.outil == router.DOCUMENTS]
    # Question mixte : une alerte porte toujours sur un achat par carte. Préciser ce
    # contexte évite de retrouver surtout les recommandations adressées aux banques.
    categories = [d["resultat"].get("categorie") for d in etat["donnees"]]
    if any(categories):
        ajout = " conseils aux utilisateurs pour les paiements par carte"
        for canal in ("en ligne", "en magasin"):
            if any(canal in c for c in categories if c):
                ajout += " " + canal
        appels = [
            Appel(a.outil, {**a.arguments, "query": a.arguments["query"][:400] + ajout})
            for a in appels
            if isinstance(a.arguments.get("query"), str)
        ]
    reussis, messages = _appeler(etat, runtime.context, appels)
    if etat["numero_manquant"] and etat["type"] == "documents":
        messages.append(SANS_NUMERO)
    passages = {p["reference"]: p for r in reussis for p in r.donnees["passages"]}
    if reussis and not passages:
        messages.append(SANS_PASSAGE)
    return {"passages": list(passages.values()), "messages": messages}


def redaction(etat: Etat, runtime: Runtime[Contexte]) -> Etat:
    """Rédiger à partir des éléments obtenus. Sans élément, le LLM n'est pas appelé."""
    resultats, passages = etat["donnees"], etat["passages"]
    if not resultats and not passages:
        return {"reponse": "\n\n".join(etat["messages"])}
    limites = etat["limites"] + etat["messages"]
    try:
        message = runtime.context.llm.invoke(
            prompts.redaction(etat["question"], resultats, passages)
        )
        reponse = message.text.strip()
        if message.response_metadata.get("done_reason") == "length":
            limites.append("Réponse interrompue à la longueur maximale configurée.")
    except PANNES as exc:
        log.error("Échec de la génération (%s).", type(exc).__name__)
        if not resultats:
            raise ServiceIndisponible(
                "Le modèle de langage ne répond pas. Vérifiez Ollama puis réessayez."
            ) from None
        reponse = "Le modèle de langage ne répond pas. Les données consultées sont affichées ci-dessous, sans commentaire."
        passages = []
    if not reponse or ABSENTE in reponse:
        if not resultats:
            return {"reponse": SANS_REPONSE, "passages": [], "limites": limites}
        reponse = reponse.replace(ABSENTE, "").strip() or SANS_REPONSE
    return {"reponse": reponse, "passages": passages, "limites": limites}


def controle(etat: Etat) -> Etat:
    """Vérifier la réponse sans LLM : citations, nombres, numéros de carte, type réel."""
    resultats, passages = etat["donnees"], etat["passages"]
    limites = list(etat["limites"])
    reponse, citees = controler_citations(retirer_liens(etat["reponse"]), len(passages))
    if resultats or passages:
        inconnus = nombres_non_fournis(
            reponse, [etat["question"], *resultats, *(p["texte"] for p in passages)]
        )
        if inconnus:
            limites.append(
                "Nombres à vérifier, absents des éléments consultés : "
                + ", ".join(inconnus)
                + "."
            )
    if passages and not citees:
        limites.append(
            "La réponse ne cite aucun passage. Vérifiez les extraits consultés."
        )
    if any("lstm" in d["resultat"] for d in resultats):
        limites.append(RAPPEL_ALERTE)
    # Le type annoncé décrit les éléments utilisés, pas l'intention du routeur.
    if resultats and passages:
        nature = "mixte"
    elif resultats or passages:
        nature = "donnees" if resultats else "documents"
    else:
        nature = "sans_resultat"
    return {
        "reponse": masquer_cartes(reponse),
        "citees": citees,
        "limites": limites,
        "type": nature,
    }


def clarification(etat: Etat) -> Etat:
    return {"reponse": SANS_NUMERO if etat["numero_manquant"] else AIDE}


def apres_routeur(etat: Etat) -> str:
    return "donnees" if etat["type"] == "mixte" else etat["type"]


def apres_donnees(etat: Etat) -> str:
    return "documents" if etat["type"] == "mixte" else "redaction"


def construire():
    graphe = StateGraph(Etat, context_schema=Contexte)
    for noeud in (routeur, donnees, documents, redaction, controle, clarification):
        graphe.add_node(noeud.__name__, noeud)
    graphe.add_edge(START, "routeur")
    graphe.add_conditional_edges(
        "routeur", apres_routeur, ["donnees", "documents", "clarification"]
    )
    graphe.add_conditional_edges("donnees", apres_donnees, ["documents", "redaction"])
    graphe.add_edge("documents", "redaction")
    graphe.add_edge("redaction", "controle")
    graphe.add_edge("controle", END)
    graphe.add_edge("clarification", END)
    return graphe.compile()


GRAPHE = construire()
