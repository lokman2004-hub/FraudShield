"""Accès à Qdrant. La collection mémorise la configuration qui l'a produite."""

from collections import Counter
from contextlib import contextmanager

from httpx import HTTPError
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ApiException

from ..erreurs import IndexIncompatible, ServiceIndisponible
from .text_splitter import Passage

APPLICATION = "fraudshield"
COMMANDE = "uv run --locked python -m backend.indexer_documents"


def _egal(champ: str, valeur: str):
    return models.FieldCondition(key=champ, match=models.MatchValue(value=valeur))


@contextmanager
def _qdrant():
    try:
        yield
    except (ApiException, HTTPError, ConnectionError):
        raise ServiceIndisponible(
            "Qdrant ne répond pas. Lancez : docker compose up -d --wait qdrant"
        ) from None


class IndexDocuments:
    def __init__(self, url: str, collection: str):
        self.collection = collection
        self._client = QdrantClient(
            url=url, timeout=10, check_compatibility=False, trust_env=False
        )

    def fermer(self):
        self._client.close()

    def signature(self) -> dict | None:
        """Configuration enregistrée à la création, ou None si la collection n'existe pas."""
        with _qdrant():
            if not self._client.collection_exists(self.collection):
                return None
            info = self._client.get_collection(self.collection)
        return dict(info.config.metadata or {})

    def verifier(self, embedding: str):
        """Refuser de comparer des vecteurs issus de deux modèles différents."""
        signature = self.signature()
        if signature is None:
            raise ServiceIndisponible(f"Aucun document indexé. Lancez : {COMMANDE}")
        if signature.get("embedding") != embedding:
            raise IndexIncompatible(
                f"Index créé avec un autre modèle que {embedding}. Réindexez les documents."
            )

    def preparer(self, signature: dict, *, recreer: bool = False):
        """Créer la collection si nécessaire, sans jamais en écraser une silencieusement."""
        actuelle = self.signature()
        if actuelle is not None and actuelle.get("application") != APPLICATION:
            raise IndexIncompatible(
                f"La collection {self.collection} n’appartient pas à FraudShield. Choisissez un autre QDRANT_COLLECTION."
            )
        attendue = {"application": APPLICATION, **signature}
        with _qdrant():
            if actuelle is not None and recreer:
                self._client.delete_collection(self.collection)
            elif actuelle == attendue:
                return
            elif actuelle is not None:
                ecarts = [k for k in attendue if actuelle.get(k) != attendue[k]]
                raise IndexIncompatible(
                    f"Configuration différente de celle de l’index ({', '.join(ecarts)}). Relancez avec --recreer ou changez QDRANT_COLLECTION."
                )
            self._client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(
                    size=signature["dimension"], distance=models.Distance.COSINE
                ),
                metadata=attendue,
            )
            for champ in ("fichier", "empreinte", "ecriture"):
                self._client.create_payload_index(
                    self.collection, champ, models.PayloadSchemaType.KEYWORD
                )

    def contenu(self) -> dict[str, Counter]:
        """Nombre de passages par version de chaque document déjà indexé."""
        versions: dict[str, Counter] = {}
        suite = None
        with _qdrant():
            while True:
                points, suite = self._client.scroll(
                    self.collection,
                    limit=1000,
                    offset=suite,
                    with_payload=["fichier", "empreinte"],
                )
                for p in points:
                    versions.setdefault(p.payload["fichier"], Counter())[
                        p.payload["empreinte"]
                    ] += 1
                if suite is None:
                    return versions

    def enregistrer(self, passages: list[Passage], vecteurs: list[list[float]]):
        """Écrire la version courante d'un document, puis retirer les précédentes."""
        points = [
            models.PointStruct(id=p.id, vector=v, payload=p.model_dump(exclude={"id"}))
            for p, v in zip(passages, vecteurs, strict=True)
        ]
        with _qdrant():
            for i in range(0, len(points), 100):
                self._client.upsert(self.collection, points[i : i + 100], wait=True)
            self._client.delete(
                self.collection,
                models.Filter(
                    must=[_egal("fichier", passages[0].fichier)],
                    must_not=[_egal("empreinte", passages[0].empreinte)],
                ),
                wait=True,
            )

    def retirer(self, fichier: str):
        with _qdrant():
            self._client.delete(
                self.collection,
                models.Filter(must=[_egal("fichier", fichier)]),
                wait=True,
            )

    def rechercher(
        self, vecteur: list[float], limite: int, score_min: float, ecriture: str
    ) -> list[tuple[Passage, float]]:
        with _qdrant():
            points = self._client.query_points(
                self.collection,
                query=vecteur,
                limit=limite,
                score_threshold=score_min,
                query_filter=models.Filter(must=[_egal("ecriture", ecriture)]),
            ).points
        return [(Passage(id=str(p.id), **p.payload), p.score) for p in points]
