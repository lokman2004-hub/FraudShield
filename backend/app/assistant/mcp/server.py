"""Serveur MCP. Il publie les fonctions de tools.py sans accès propre à la base.

Le jeton de session de l'analyste est fourni à chaque appel par une fonction,
selon le transport : lié à la requête en mémoire, ou lu dans l'en-tête HTTP.
"""

import logging
from collections.abc import Callable
from functools import partial
from typing import Annotated

import anyio
from fastapi.responses import JSONResponse
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import Headers, State
from starlette.types import ASGIApp, Receive, Scope, Send

from .. import tools
from ..erreurs import ErreurOutil

log = logging.getLogger(__name__)
Identifiant = Annotated[int, Field(ge=1, le=2**63 - 1)]
Requete = Annotated[str, Field(min_length=3, max_length=500)]
LECTURE = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, open_world_hint=False
)


def _echec(code: str, message: str) -> CallToolResult:
    """Erreur MCP avec un code exploitable par le client, sans analyser de texte."""
    return CallToolResult(
        content=[TextContent(type="text", text=message)],
        structured_content={"code": code, "message": message},
        is_error=True,
    )


def creer_serveur(state: State, jeton: Callable[[Context], str | None]) -> MCPServer:
    mcp = MCPServer(
        "FraudShield",
        # Ne pas laisser le SDK reconfigurer les journaux de toute l'application.
        log_level=None,
        instructions="Consultation en lecture seule. Une alerte est à examiner, ce n’est pas une fraude confirmée.",
    )

    async def executer(ctx: Context, fonction, *args):
        try:
            # SQL, XAI et embeddings sont bloquants : les sortir de la boucle asynchrone.
            return await anyio.to_thread.run_sync(
                partial(fonction, state, jeton(ctx), *args)
            )
        except ErreurOutil as exc:
            return _echec(exc.code, str(exc))
        except SQLAlchemyError as exc:
            log.error("Erreur PostgreSQL dans un outil MCP (%s).", type(exc).__name__)
            return _echec("indisponible", "La base de données ne répond pas.")
        except Exception as exc:  # noqa: BLE001 - aucune donnée dans les journaux
            log.error("Erreur interne dans un outil MCP (%s).", type(exc).__name__)
            return _echec("indisponible", "Échec interne de l’outil.")

    @mcp.tool(annotations=LECTURE)
    async def get_dashboard_stats(
        ctx: Context, import_id: Identifiant | None = None
    ) -> tools.Statistiques:
        """Nombre de transactions analysées et d'alertes, au total et par modèle (LSTM, autoencodeur, les deux). Sans import_id : toute la base."""
        return await executer(ctx, tools.statistiques, import_id)

    @mcp.tool(annotations=LECTURE)
    async def get_import_details(
        ctx: Context, import_id: Identifiant | None = None
    ) -> tools.BilanImport:
        """Bilan d'un import CSV : date, lignes, doublons, alertes, seuils des modèles. Sans import_id : le dernier import."""
        return await executer(ctx, tools.bilan_import, import_id)

    @mcp.tool(annotations=LECTURE)
    async def get_transaction_details(
        ctx: Context, transaction_id: Identifiant
    ) -> tools.Analyse:
        """Une transaction, signalée ou non : montant, date, scores, seuils, modèles qui l'ont signalée."""
        return await executer(ctx, tools.transaction, transaction_id)

    @mcp.tool(annotations=LECTURE)
    async def get_alert_details(ctx: Context, alert_id: Identifiant) -> tools.Analyse:
        """Une alerte : montant, date, scores LSTM et autoencodeur, seuils, modèles déclencheurs."""
        return await executer(ctx, tools.alerte, alert_id)

    @mcp.tool(annotations=LECTURE)
    async def get_alert_explanation(
        ctx: Context, alert_id: Identifiant
    ) -> tools.ExplicationAlerte:
        """Explication XAI d'une alerte : pourquoi elle a été déclenchée, variables qui ont le plus compté."""
        return await executer(ctx, tools.explication, alert_id)

    @mcp.tool(annotations=LECTURE)
    async def search_documents(ctx: Context, query: Requete) -> tools.ResultatRecherche:
        """Cherche dans les guides et rapports sur la carte bancaire, la fraude, l'authentification (3-D Secure) et les précautions à prendre."""
        return await executer(ctx, tools.documents, query)

    return mcp


def _porteur(headers) -> str | None:
    schema, _, jeton = headers.get("authorization", "").partition(" ")
    return jeton.strip() or None if schema.lower() == "bearer" else None


def jeton_http(ctx: Context) -> str | None:
    return _porteur(ctx.request_context.request.headers)


class AccesMCP:
    """Refuser /mcp sans jeton de session valide, avant tout traitement MCP."""

    def __init__(self, app: ASGIApp, state: State):
        self.app = app
        self.state = state

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        def verifier():
            with tools.acces(self.state, _porteur(Headers(scope=scope))):
                pass

        try:
            await anyio.to_thread.run_sync(verifier)
        except ErreurOutil as exc:
            refus = JSONResponse(
                {"detail": str(exc)}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
            return await refus(scope, receive, send)
        await self.app(scope, receive, send)
