"""Contrôles déterministes appliqués avant et après le LLM, sans dépendre d'un prompt."""

import json
import re
from collections.abc import Iterable

# 13 à 19 chiffres, avec espaces ou tirets : format d'un numéro de carte.
CARTE = re.compile(r"(?<!\d)\d(?:[ \u00a0\u202f-]?\d){12,18}(?!\d)")
NOMBRE = re.compile(
    r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?!\d)|\d+(?:[.,]\d+)?"
)
CITATION = re.compile(r"\[(\d{1,2}(?:\s*[,;]\s*\d{1,2})*)\]")


def masquer_cartes(texte: str) -> str:
    return CARTE.sub("[numéro masqué]", texte)


def retirer_liens(texte: str) -> str:
    """Garder le libellé des liens et images Markdown, sans adresse à charger."""
    return re.sub(r"!?\[([^\]\n]*)\]\([^)\n]*\)", r"\1", texte)


def nettoyer_donnees(valeur):
    """Appliquer le masque à toutes les chaînes d'un résultat structuré."""
    if isinstance(valeur, str):
        return masquer_cartes(valeur)
    if isinstance(valeur, dict):
        return {k: nettoyer_donnees(v) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [nettoyer_donnees(v) for v in valeur]
    return valeur


def _nombres(texte: str) -> dict[str, float]:
    """Associer chaque écriture d'un nombre à sa valeur."""
    texte = re.sub(r"\b3[- ]?D\b", " ", texte)  # 3-D Secure est un nom.
    valeurs = {}
    for ecrit in NOMBRE.findall(texte):
        valeurs[ecrit] = float(re.sub(r"[ \u00a0\u202f]", "", ecrit).replace(",", "."))
    return valeurs


def identifiants(texte: str) -> set[int]:
    """Entiers réellement écrits par l'utilisateur."""
    return {int(v) for v in _nombres(texte).values() if v == int(v)}


def nombres_non_fournis(reponse: str, contexte: Iterable) -> list[str]:
    """Nombres de la réponse absents du contexte, arrondis d'affichage acceptés."""
    texte = " ".join(
        c if isinstance(c, str) else json.dumps(c, ensure_ascii=False) for c in contexte
    )
    connus = set(_nombres(texte).values())
    corps = CITATION.sub(" ", reponse)
    corps = re.sub(r"(?m)^\s*\d{1,2}[.)]\s", " ", corps)  # numéros de liste
    inconnus = []
    for ecrit, valeur in _nombres(corps).items():
        decimales = len(re.split(r"[.,]", ecrit)[1]) if re.search(r"[.,]", ecrit) else 0
        if not any(round(c, decimales) == valeur for c in connus):
            inconnus.append(ecrit)
    return inconnus


def controler_citations(reponse: str, nombre: int) -> tuple[str, set[int]]:
    """Retirer les renvois vers des sources inexistantes et lister les autres."""
    citees: set[int] = set()

    def remplacer(match):
        valides = [
            int(n) for n in re.findall(r"\d+", match[1]) if 1 <= int(n) <= nombre
        ]
        citees.update(valides)
        return "".join(f"[{n}]" for n in valides)

    return CITATION.sub(remplacer, reponse), citees
