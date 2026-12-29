import logging
import pickle
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from .api.dependencies import analyste
from .api.routes import (
    alerts,
    assistant,
    auth,
    dashboard,
    health,
    imports,
    transactions,
)
from .assistant.mcp.server import AccesMCP, creer_serveur, jeton_http
from .assistant.rag.retriever import Recherche
from .core.config import Settings
from .db.session import make_engine
from .services.analysis_service import Moteur

log = logging.getLogger(__name__)


def erreur(status: int, detail: str):
    return JSONResponse(
        {"detail": detail}, status_code=status, headers={"Cache-Control": "no-store"}
    )


class LimiteCorps:
    """Limiter aussi les transferts sans Content-Length avant le décodage multipart."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        request = Request(scope)
        limit = request.app.state.settings.max_csv_bytes + 65536
        if scope["path"] == "/auth/login":
            limit = 16384
        length = request.headers.get("content-length", "0")
        if not length.isdecimal() or len(length) > 15 or int(length) > limit:
            return await erreur(413, "Requête trop volumineuse.")(scope, receive, send)
        size = 0

        async def bounded():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                raise HTTPException(413, "Requête trop volumineuse.")
            return message

        await self.app(scope, bounded, send)


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or Settings.from_env()
        app.state.settings = config
        app.state.db = make_engine(config.database_url)
        app.state.recherche = Recherche(config.assistant)
        try:
            try:
                app.state.moteur = Moteur.charger(config.artifacts)
            except (
                OSError,
                EOFError,
                pickle.UnpicklingError,
                ValueError,
                RuntimeError,
                TypeError,
                KeyError,
                IndexError,
            ) as exc:
                log.error(
                    "Chargement des artefacts impossible (%s). Vérifiez les trois fichiers et leurs paramètres.",
                    type(exc).__name__,
                )
                app.state.moteur = None
            async with mcp.session_manager.run():
                yield
        finally:
            app.state.recherche.index.fermer()
            app.state.db.dispose()

    app = FastAPI(title="FraudShield", version="1.0", lifespan=lifespan)
    origins = settings.origins if settings else Settings.read_origins()

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError):
        if request.url.path == "/auth/login":
            return erreur(422, "Vérifiez l’adresse e-mail et le mot de passe.")
        return erreur(
            422, "Paramètres invalides ou champ obligatoire manquant. Consultez /docs."
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if isinstance(exc, HTTPException):
            return erreur(exc.status_code, exc.detail)
        return erreur(
            exc.status_code,
            {404: "Route introuvable.", 405: "Méthode non autorisée."}.get(
                exc.status_code, "Requête invalide."
            ),
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        log.error("Erreur PostgreSQL (%s).", type(exc).__name__)
        return erreur(
            503, "Erreur PostgreSQL. Vérifiez la connexion et les migrations."
        )

    @app.middleware("http")
    async def protection(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method == "POST"
            and origin
            and origin not in origins
            and origin != str(request.base_url).rstrip("/")
        ):
            return erreur(403, "Origine non autorisée.")
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001 - éviter toute fuite dans les journaux ASGI
            # Les exceptions de validation, SQL et CSV peuvent contenir les valeurs d'entrée.
            log.error("Erreur interne (%s).", type(exc).__name__)
            return erreur(500, "Erreur interne du serveur.")
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(LimiteCorps)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["Content-Disposition"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    protected = APIRouter(dependencies=[Depends(analyste)])
    protected.include_router(imports.router)
    protected.include_router(transactions.router)
    protected.include_router(alerts.router)
    protected.include_router(dashboard.router)
    protected.include_router(assistant.router)
    app.include_router(protected)

    # Mêmes outils que l'assistant, pour un client MCP externe muni d'un jeton de session.
    mcp = creer_serveur(app.state, jeton_http)
    transport = mcp.streamable_http_app(json_response=True, stateless_http=True)
    app.add_route("/mcp", AccesMCP(transport, app.state), include_in_schema=False)
    return app


app = create_app()
