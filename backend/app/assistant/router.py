"""Choix des outils. Le LLM propose, ce module contrôle ce qui peut être appelé.

Ce choix n'accorde aucun droit : chaque outil MCP revérifie la session.
"""

import re

from langchain_core.language_models import BaseChatModel

from . import prompts
from .controles import identifiants
from .mcp.client import Appel

DOCUMENTS = "search_documents"
# Outils qui exigent un numéro donné par l'utilisateur.
NUMERO = {
    "get_transaction_details": "transaction_id",
    "get_alert_details": "alert_id",
    "get_alert_explanation": "alert_id",
}
MAXIMUM = 4


def proposer(
    llm: BaseChatModel, outils: list[dict], question: str, precedentes: list[str]
) -> list[Appel]:
    """Appel d'outils natif du modèle. Son texte éventuel est ignoré."""
    message = llm.bind_tools(outils).invoke(prompts.routage(question, precedentes))
    return [
        Appel(a["name"], {k: v for k, v in a["args"].items() if v is not None})
        for a in message.tool_calls
    ]


def regles(question: str, precedentes: list[str]) -> list[Appel]:
    """Repli par mots-clés, quand le modèle ne propose aucun outil."""
    q = question.lower()
    appels = []
    numero = r"\s*(?:n[°ºo]\s*)?(\d+)"
    contexte = [q, *(p.lower() for p in reversed(precedentes))]

    def cible(nom):
        for texte in (
            contexte if re.search(rf"\b(cette|cet|l[ea’'])\s*{nom}", q) else [q]
        ):
            if m := re.search(nom + numero, texte):
                return int(m[1])
        return None

    xai = re.search(r"xai|expliqu|pourquoi|contribu|variable", q)
    if (n := cible("alerte")) is not None:
        nom = "get_alert_explanation" if xai else "get_alert_details"
        appels.append(Appel(nom, {"alert_id": n}))
    elif (n := cible("transaction")) is not None:
        appels.append(Appel("get_transaction_details", {"transaction_id": n}))
    elif (n := cible("import")) is not None or "dernier import" in q:
        appels.append(Appel("get_import_details", {"import_id": n} if n else {}))
    elif re.search(r"combien|nombre|taux d.alerte|statistique", q) and re.search(
        r"alerte|transaction|import", q
    ):
        appels.append(Appel("get_dashboard_stats"))
    if re.search(
        r"document|guide|précaution|protég|prévention|conseil|recommand|3-?d|phishing|hameçon|opposition|qu.est-ce|signifie",
        q,
    ) or (
        # Question générale du domaine, sans numéro à demander.
        not appels
        and re.search(r"fraud|carte|banc|banque|paiement|skimming", q)
        and not re.search(r"alerte|transaction|import\b", q)
    ):
        appels.append(Appel(DOCUMENTS, {"query": question[:500]}))
    return appels


def valider(
    appels: list[Appel], outils: list[dict], question: str, precedentes: list[str]
) -> tuple[list[Appel], bool]:
    """Garder les outils publiés et les numéros écrits par l'utilisateur.

    Renvoie aussi un indicateur : un numéro nécessaire manque ou a été inventé.
    """
    connus = {o["function"]["name"] for o in outils}
    ecrits = identifiants(" ".join([question, *precedentes]))
    gardes, numero_manquant = [], False

    def fourni(valeur):
        # Le modèle peut proposer un objet ou une liste à la place d'un nombre.
        return type(valeur) is int and valeur in ecrits

    for appel in appels:
        if appel.outil not in connus or appel in gardes:
            continue
        if appel.outil in NUMERO:
            if not fourni(appel.arguments.get(NUMERO[appel.outil])):
                numero_manquant = True
                continue
        elif "import_id" in appel.arguments and not fourni(
            appel.arguments["import_id"]
        ):
            # Un filtre inventé changerait le périmètre des chiffres.
            appel = Appel(appel.outil)
            if appel in gardes:
                continue
        gardes.append(appel)
    return gardes[:MAXIMUM], numero_manquant


def categorie(appels: list[Appel]) -> str:
    documents = any(a.outil == DOCUMENTS for a in appels)
    donnees = any(a.outil != DOCUMENTS for a in appels)
    if documents and donnees:
        return "mixte"
    return "documents" if documents else "donnees" if donnees else "clarification"
