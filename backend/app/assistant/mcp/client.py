"""Adaptateur synchrone entre le graphe et un serveur MCP."""

from dataclasses import dataclass, field

import anyio
from mcp import Client
from mcp.server.mcpserver import MCPServer

from ..erreurs import ErreurOutil


@dataclass(frozen=True)
class Appel:
    outil: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Resultat:
    appel: Appel
    donnees: dict | None = None
    erreur: ErreurOutil | None = None


def _erreur(result) -> ErreurOutil:
    if result.structured_content:
        return ErreurOutil(**result.structured_content)
    # Refus du SDK : outil inconnu ou arguments hors schéma. Ne pas recopier la saisie.
    return ErreurOutil("parametres", "Paramètres refusés par l’outil.")


class ClientOutils:
    """Une connexion en mémoire par lot d'appels, limitée à la question en cours."""

    def __init__(self, serveur: MCPServer):
        self._serveur = serveur

    def lister(self) -> list[dict]:
        """Outils au format attendu par bind_tools de LangChain."""

        async def executer():
            async with Client(self._serveur) as client:
                return (await client.list_tools()).tools

        return [
            {
                "type": "function",
                "function": {
                    "name": o.name,
                    "description": o.description,
                    "parameters": o.input_schema,
                },
            }
            for o in anyio.run(executer)
        ]

    def appeler(self, appels: list[Appel]) -> list[Resultat]:
        async def executer():
            async with Client(self._serveur) as client:
                return [await client.call_tool(a.outil, a.arguments) for a in appels]

        return [
            Resultat(a, erreur=_erreur(r))
            if r.is_error
            else Resultat(a, donnees=r.structured_content)
            for a, r in zip(appels, anyio.run(executer), strict=True)
        ]
