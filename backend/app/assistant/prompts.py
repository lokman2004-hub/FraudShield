"""Chargement des consignes et mise en forme du contexte envoyé au LLM."""

import json
from functools import cache

from langchain_core.messages import HumanMessage, SystemMessage

from ..core.config import ROOT

DOSSIER = ROOT / "prompts"


@cache
def consigne(nom: str) -> SystemMessage:
    chemin = DOSSIER / f"{nom}_prompt.txt"
    return SystemMessage(chemin.read_text(encoding="utf-8"))


def routage(question: str, precedentes: list[str]) -> list:
    texte = ""
    if precedentes:
        texte = "Questions précédentes de l’utilisateur, de la plus ancienne à la plus récente :\n"
        texte += "\n".join(f"- {q}" for q in precedentes) + "\n\n"
    return [consigne("router"), HumanMessage(f"{texte}Question à router :\n{question}")]


def redaction(question: str, donnees: list[dict], passages: list[dict]) -> list:
    """Choisir la consigne selon les éléments réellement obtenus, pas selon le routage."""
    nom = "combined" if donnees and passages else "data" if donnees else "rag"
    blocs = []
    if donnees:
        contenu = json.dumps(donnees, ensure_ascii=False, indent=1)
        blocs.append(f"<resultats_fraudshield>\n{contenu}\n</resultats_fraudshield>")
    for i, p in enumerate(passages, 1):
        # Empêcher un document de fermer sa propre balise.
        texte = p["texte"].replace("<", "‹").replace(">", "›")
        source = p["titre"] or p["fichier"]
        blocs.append(
            f'<extrait numero="{i}" source="{source}, page {p["page"]}">\n{texte}\n</extrait>'
        )
    blocs.append(f"Question de l’analyste :\n{question}")
    return [consigne(nom), HumanMessage("\n\n".join(blocs))]
