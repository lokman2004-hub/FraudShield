import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
LOCAL_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"


def positive_int(key: str, default: int) -> int:
    value = os.getenv(key, str(default))
    if not value.isdecimal() or len(value) > 10 or int(value) <= 0:
        raise ValueError(f"{key} doit être un entier positif.")
    return int(value)


@dataclass(frozen=True)
class ReglagesAssistant:
    """Modèles locaux, index documentaire et bornes de l'assistant."""

    ollama_url: str = "http://127.0.0.1:11434"
    llm: str = "qwen3:8b"
    embedding: str = "bge-m3"
    delai_llm: int = 120  # secondes
    contexte_llm: int = 8192  # jetons lus et écrits par le LLM
    reponse_max: int = 700  # jetons générés
    qdrant_url: str = "http://127.0.0.1:56333"
    collection: str = "fraudshield_documents"
    documents: Path = ROOT / "knowledge_base" / "documents"
    chunk_taille: int = 1500  # caractères
    chunk_chevauchement: int = 200
    passages: int = 4
    # Mesuré avec bge-m3 sur ces documents. À recalibrer si le modèle change.
    score_min: float = 0.45

    def __post_init__(self):
        if self.chunk_chevauchement >= self.chunk_taille:
            raise ValueError("CHUNK_CHEVAUCHEMENT doit être inférieur à CHUNK_TAILLE.")
        if not 0 <= self.score_min <= 1:
            raise ValueError("RAG_SCORE_MIN doit être compris entre 0 et 1.")

    @classmethod
    def from_env(cls):
        return cls(
            ollama_url=os.getenv("OLLAMA_URL", cls.ollama_url).rstrip("/"),
            llm=os.getenv("ASSISTANT_LLM", cls.llm),
            embedding=os.getenv("ASSISTANT_EMBEDDING", cls.embedding),
            delai_llm=positive_int("ASSISTANT_DELAI", cls.delai_llm),
            contexte_llm=positive_int("ASSISTANT_CONTEXTE", cls.contexte_llm),
            reponse_max=positive_int("ASSISTANT_REPONSE_MAX", cls.reponse_max),
            qdrant_url=os.getenv("QDRANT_URL", cls.qdrant_url).rstrip("/"),
            collection=os.getenv("QDRANT_COLLECTION", cls.collection),
            chunk_taille=positive_int("CHUNK_TAILLE", cls.chunk_taille),
            chunk_chevauchement=positive_int(
                "CHUNK_CHEVAUCHEMENT", cls.chunk_chevauchement
            ),
            passages=positive_int("RAG_PASSAGES", cls.passages),
            score_min=float(os.getenv("RAG_SCORE_MIN", cls.score_min)),
        )


@dataclass(frozen=True)
class Settings:
    database_url: str = field(repr=False)
    card_secret: bytes = field(repr=False)
    origins: tuple[str, ...] = tuple(LOCAL_ORIGINS.split(","))
    session_minutes: int = 480
    max_csv_bytes: int = 10 * 1024 * 1024
    max_csv_rows: int = 50_000
    artifacts: Path = ROOT / "artifacts"
    assistant: ReglagesAssistant = field(default_factory=ReglagesAssistant)

    @staticmethod
    def read_origins() -> tuple[str, ...]:
        origins = tuple(
            s.strip() for s in os.getenv("CORS_ORIGINS", LOCAL_ORIGINS).split(",")
        )
        for origin in origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"https", "http"}
                or not url.hostname
                or "*" in origin
                or url.username
                or url.path
                or url.query
                or url.fragment
            ):
                raise ValueError("CORS_ORIGINS attend des origines HTTP(S) explicites.")
        return origins

    @classmethod
    def from_env(cls):
        secret = os.environ.get("CARD_SECRET", "").encode()
        if len(secret) < 32:
            raise ValueError(
                "Configurer CARD_SECRET avec au moins 32 octets aléatoires."
            )
        return cls(
            database_url=os.environ["DATABASE_URL"],
            card_secret=secret,
            origins=cls.read_origins(),
            session_minutes=positive_int("SESSION_MINUTES", 480),
            max_csv_bytes=positive_int("MAX_CSV_BYTES", 10485760),
            max_csv_rows=positive_int("MAX_CSV_ROWS", 50000),
            assistant=ReglagesAssistant.from_env(),
        )
