"""Documents fictifs, embeddings déterministes et Qdrant éphémère."""

import re
from dataclasses import replace
from uuid import uuid4
from zlib import crc32

import pymupdf
import pytest

from backend.app.assistant.erreurs import (
    DocumentInvalide,
    IndexIncompatible,
    ServiceIndisponible,
)
from backend.app.assistant.rag.document_loader import lire_fiches, lire_pdf, nettoyer
from backend.app.assistant.rag.embeddings import Embeddings
from backend.app.assistant.rag.indexer import indexer
from backend.app.assistant.rag.retriever import Recherche
from backend.app.assistant.rag.text_splitter import decouper
from backend.app.assistant.rag.vector_store import IndexDocuments
from backend.app.core.config import ReglagesAssistant

OPPOSITION = "DOCUMENT DE TEST. Carte perdue : faites opposition auprès de la banque."
CODE = "DOCUMENT DE TEST. Le code secret ne doit jamais être communiqué au téléphone."


def pdf(chemin, *pages, image=False):
    with pymupdf.open() as doc:
        for texte in pages:
            page = doc.new_page()
            if texte:
                page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), texte)
            elif image:
                pix = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
                page.insert_image(pymupdf.Rect(50, 50, 90, 90), pixmap=pix)
        doc.save(chemin)
    return chemin


class FauxEmbeddings:
    """Sac de mots haché : deux textes proches partagent des mots."""

    def __init__(self, modele="test-mots", dimension=512):
        self.modele, self.dimension, self.appels = modele, dimension, 0

    def question(self, texte):
        vecteur = [0.0] * self.dimension
        for mot in re.findall(r"\w{4,}", texte.lower()):
            vecteur[crc32(mot.encode()) % self.dimension] += 1.0
        return vecteur if any(vecteur) else [1.0] + vecteur[1:]

    def documents(self, textes):
        self.appels += len(textes)
        return [self.question(t) for t in textes]


@pytest.fixture
def dossier(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    pdf(documents / "guide_test.pdf", OPPOSITION, "", CODE)
    return documents


@pytest.fixture
def reglages(qdrant, dossier):
    return ReglagesAssistant(
        qdrant_url=qdrant,
        collection="test_" + uuid4().hex,
        documents=dossier,
        score_min=0.3,
    )


@pytest.fixture
def index(reglages):
    index = IndexDocuments(reglages.qdrant_url, reglages.collection)
    yield index
    index.fermer()


def test_lecture_pages_et_metadonnees(dossier):
    (dossier.parent / "sources.toml").write_text(
        '["guide_test.pdf"]\ntitre = "Guide fictif"\ninconnu = "ignoré"\n'
    )
    doc = lire_pdf(dossier / "guide_test.pdf", lire_fiches(dossier)["guide_test.pdf"])
    assert doc.fichier == "guide_test.pdf" and doc.fiche == {"titre": "Guide fictif"}
    assert doc.nombre_pages == 3 and doc.sans_texte == [2] and doc.a_ocr == []
    # Le numéro de page ne se décale pas après une page vide.
    assert [(p.numero, p.texte) for p in doc.pages] == [(1, OPPOSITION), (3, CODE)]


def test_page_image_signalee_pour_ocr(tmp_path):
    doc = lire_pdf(pdf(tmp_path / "scan.pdf", "", image=True))
    assert doc.a_ocr == [1] and doc.pages == []


def test_pdf_invalide(tmp_path):
    for nom, contenu in (("faux.pdf", b"pas un pdf"), ("vide.pdf", b"")):
        (tmp_path / nom).write_bytes(contenu)
        with pytest.raises(DocumentInvalide):
            lire_pdf(tmp_path / nom)
    with pymupdf.open() as doc:
        doc.new_page()
        doc.save(
            tmp_path / "chiffre.pdf",
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw="secret",
            owner_pw="secret",
        )
    with pytest.raises(DocumentInvalide, match="mot de passe"):
        lire_pdf(tmp_path / "chiffre.pdf")


def test_nettoyage_prudent():
    assert (
        nettoyer("con\ufb01dentiel\u00a0: 5\u202f000 m²") == "confidentiel : 5 000 m²"
    )
    assert nettoyer("une ligne\ncoupée.\nPhrase") == "une ligne coupée.\nPhrase"
    assert nettoyer("anti-\ncybercriminalité") == "anti-cybercriminalité"
    assert nettoyer("Liste :\n•\t\x07un\n•\tdeux") == "Liste :\n• un\n• deux"
    assert nettoyer("Sommaire........12") == "Sommaire 12"


def test_decoupage_conserve_la_source(tmp_path):
    longue = " ".join(f"Phrase numéro {i} du document de test." for i in range(60))
    doc = lire_pdf(pdf(tmp_path / "long.pdf", longue, CODE), {"organisme": "Test"})
    passages = decouper(doc, 300, 60)
    assert len(passages) > 5 and all(len(p.texte) <= 300 for p in passages)
    assert {p.page for p in passages} == {1, 2}
    assert all(p.fichier == "long.pdf" and p.organisme == "Test" for p in passages)
    assert len({p.id for p in passages}) == len(passages)
    assert [p.id for p in decouper(doc, 300, 60)] == [p.id for p in passages]
    # Rien ne disparaît entre deux passages.
    texte = " ".join(p.texte for p in passages)
    assert all(f"numéro {i} du" in texte for i in range(60))


def test_indexation_repetee_et_document_modifie(reglages, index, dossier):
    emb = FauxEmbeddings()
    (dossier / "casse.pdf").write_bytes(b"pas un pdf")
    bilan = indexer(reglages, index, emb)
    assert (bilan.documents, bilan.pages, bilan.pages_sans_texte) == (1, 3, 1)
    assert bilan.chunks == 2 and bilan.etats == {"guide_test.pdf": "ajouté"}
    assert list(bilan.erreurs) == ["casse.pdf"]

    calculs = emb.appels
    assert indexer(reglages, index, emb).etats == {"guide_test.pdf": "inchangé"}
    assert emb.appels == calculs
    assert sum(index.contenu()["guide_test.pdf"].values()) == 2

    pdf(dossier / "guide_test.pdf", CODE)
    assert "modifié" in indexer(reglages, index, emb).etats["guide_test.pdf"]
    assert list(index.contenu()["guide_test.pdf"].values()) == [1]

    (dossier / "guide_test.pdf").unlink()
    assert indexer(reglages, index, emb).absents == ["guide_test.pdf"]
    assert "guide_test.pdf" in index.contenu()
    indexer(reglages, index, emb, retirer_absents=True)
    assert index.contenu() == {}


def test_recherche_source_et_absence(reglages, index):
    emb = FauxEmbeddings()
    recherche = Recherche(reglages, index, emb)
    with pytest.raises(ServiceIndisponible, match="Aucun document"):
        recherche.passages("carte perdue")
    indexer(reglages, index, emb)
    (premier, score), *_ = recherche.passages("Faire opposition sur une carte perdue")
    assert (premier.fichier, premier.page) == ("guide_test.pdf", 1)
    assert "opposition" in premier.texte and score > 0.3
    assert recherche.passages("Code secret demandé au téléphone")[0][0].page == 3
    assert recherche.passages("Recette traditionnelle du couscous") == []


def test_embedding_incompatible(reglages, index):
    indexer(reglages, index, FauxEmbeddings())
    autre = FauxEmbeddings("autre-modele", 64)
    with pytest.raises(IndexIncompatible, match="autre modèle"):
        Recherche(reglages, index, autre).passages("carte perdue")
    with pytest.raises(IndexIncompatible, match="--recreer"):
        indexer(reglages, index, autre)
    with pytest.raises(IndexIncompatible, match="chunk_taille"):
        indexer(replace(reglages, chunk_taille=400), index, FauxEmbeddings())
    assert sum(index.contenu()["guide_test.pdf"].values()) == 2  # Index intact.
    indexer(reglages, index, autre, recreer=True)
    assert Recherche(reglages, index, autre).passages("carte perdue opposition")


def test_collection_etrangere_jamais_ecrasee(reglages, index):
    from qdrant_client import QdrantClient, models

    client = QdrantClient(url=reglages.qdrant_url)
    client.create_collection(
        reglages.collection,
        vectors_config=models.VectorParams(size=4, distance=models.Distance.DOT),
    )
    for recreer in (False, True):
        with pytest.raises(IndexIncompatible, match="n’appartient pas"):
            indexer(reglages, index, FauxEmbeddings(), recreer=recreer)
    assert client.get_collection(reglages.collection).config.params.vectors.size == 4
    client.close()


def test_services_arretes():
    eteint = ReglagesAssistant(
        ollama_url="http://127.0.0.1:9", qdrant_url="http://127.0.0.1:9"
    )
    with pytest.raises(ServiceIndisponible, match="Ollama"):
        Embeddings(eteint).question("test")
    with pytest.raises(ServiceIndisponible, match="Qdrant"):
        IndexDocuments(eteint.qdrant_url, "x").signature()
